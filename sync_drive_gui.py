"""
================================================================================
GOOGLE DRIVE FOLDER SYNC - GUI VERSION
================================================================================

Project: Intelligent folder synchronization tool for Google Drive
Author: Created for KS College folder management
Version: 2.0 - Cyberpunk Edition
Date: December 2024

DESCRIPTION:
    This application provides an easy-to-use GUI for syncing local folders to
    Google Drive while preserving the exact folder structure. It intelligently
    handles file updates by comparing modification timestamps and only uploads
    files that have been modified after a specified date.

KEY FEATURES:
    - Preserves complete folder hierarchy (creates missing folders in Drive)
    - Smart file comparison (only uploads newer files)
    - Handles duplicates (keeps the newest version)
    - Tracks sync history for multiple folders
    - Auto-saves last sync dates for easy re-sync
    - Real-time progress logging with cyberpunk UI
    - Resumes interrupted uploads

USE CASE:
    Perfect for backing up college folders, project directories, or any
    folder structure where you want incremental backups without manually
    managing which files changed.

REQUIREMENTS:
    - Python 3.8+
    - Google Drive API credentials (credentials.json)
    - Libraries: google-auth, google-auth-oauthlib, google-api-python-client

FILES CREATED:
    - sync_config.json: Stores sync history and settings
    - token.pickle: Stores Google authentication token
    
USAGE:
    1. Place credentials.json in the same folder as this script
    2. Run: python sync_drive_gui.py
    3. Select local folder, enter Drive folder name and last sync date
    4. Click "Start Sync" and watch the magic happen!

================================================================================
"""

import os
# import io
import json
import threading
from datetime import datetime
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError
import pickle
import mimetypes
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

# Google Drive API scope - allows file creation and management
# If modifying these scopes, delete the token.pickle file
SCOPES = ['https://www.googleapis.com/auth/drive.file']

# Configuration file to store sync history and settings
CONFIG_FILE = 'sync_config.json'

# Get the directory where the script is located
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Cyberpunk color scheme
COLORS = {
    'bg_dark': '#0a0e27',           # Deep dark blue background
    'bg_medium': '#1a1f3a',         # Medium dark for panels
    'bg_light': '#252a48',          # Lighter dark for inputs
    'accent_cyan': '#00ff9f',       # Neon cyan
    'accent_pink': '#ff0080',       # Neon pink
    'accent_purple': '#bd00ff',     # Neon purple
    'accent_blue': '#00d4ff',       # Neon blue
    'text_bright': '#e0e0e0',       # Bright text
    'text_dim': '#8892b0',          # Dimmed text
    'success': '#00ff9f',           # Success green-cyan
    'warning': '#ffaa00',           # Warning orange
    'error': '#ff0055',             # Error red-pink
}

# Helper function to get full path relative to script directory
def get_script_path(filename):
    """Get full path for a file in the script's directory."""
    return os.path.join(SCRIPT_DIR, filename)


class DriveSync:
    """
    Core synchronization engine for Google Drive uploads.
    
    This class handles all interactions with the Google Drive API including
    authentication, folder creation, file uploads, and intelligent sync logic.
    """
    
    def __init__(self, log_callback=None, progress_callback=None):
        """
        Initialize the DriveSync engine.
        
        Args:
            log_callback: Optional function to call with log messages
            progress_callback: Optional function to call with progress updates
        """
        self.service = None  # Google Drive API service object
        self.folder_cache = {}  # Cache folder IDs to reduce API calls
        self.log_callback = log_callback
        self.progress_callback = progress_callback
        self.total_size_uploaded = 0
        self.current_file = ""
        
    def log(self, message):
        """
        Send log message to callback function or print to console.
        
        Args:
            message: String message to log
        """
        if self.log_callback:
            self.log_callback(message)
        else:
            print(message)
    
    def update_progress(self, current_file, size_uploaded):
        """
        Update progress information.
        
        Args:
            current_file: Name of file currently being processed
            size_uploaded: Size of file in bytes
        """
        self.current_file = current_file
        self.total_size_uploaded += size_uploaded
        if self.progress_callback:
            self.progress_callback(current_file, self.total_size_uploaded)
    
    def authenticate(self):
        """
        Authenticate with Google Drive API using OAuth 2.0.
        
        This method handles the entire authentication flow:
        - Loads existing credentials from token.pickle if available
        - Refreshes expired tokens automatically
        - Initiates OAuth flow for new users
        - Saves credentials for future use
        
        Raises:
            FileNotFoundError: If credentials.json is not found
        """
        creds = None
        
        # Use paths relative to script directory
        token_path = get_script_path('token.pickle')
        creds_path = get_script_path('credentials.json')
        
        # Check if we have saved credentials
        if os.path.exists(token_path):
            with open(token_path, 'rb') as token:
                creds = pickle.load(token)
        
        # Validate and refresh credentials if needed
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                # Refresh expired token
                creds.refresh(Request())
            else:
                # New authentication required
                if not os.path.exists(creds_path):
                    raise FileNotFoundError(
                        f"credentials.json not found!\n\n"
                        f"Please download it from Google Cloud Console and place it in:\n"
                        f"{SCRIPT_DIR}"
                    )
                flow = InstalledAppFlow.from_client_secrets_file(creds_path, SCOPES)
                creds = flow.run_local_server(port=0)
            
            # Save credentials for next run
            with open(token_path, 'wb') as token:
                pickle.dump(creds, token)
        
        # Build the Drive API service
        self.service = build('drive', 'v3', credentials=creds)
        self.log("✓ Successfully authenticated with Google Drive\n")
    
    def get_folder_id(self, folder_name, parent_id='root'):
        """
        Get or create a folder in Google Drive.
        
        This method searches for an existing folder by name within a parent folder.
        If not found, it creates a new folder. Results are cached to minimize API calls.
        
        Args:
            folder_name: Name of the folder to find or create
            parent_id: ID of parent folder ('root' for Drive root)
            
        Returns:
            String ID of the folder
        """
        # Check cache first
        cache_key = f"{parent_id}/{folder_name}"
        
        if cache_key in self.folder_cache:
            return self.folder_cache[cache_key]
        
        # Search for existing folder in Drive
        query = f"name='{folder_name}' and '{parent_id}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"
        results = self.service.files().list(q=query, fields='files(id, name)').execute()
        folders = results.get('files', [])
        
        if folders:
            # Folder exists, use it
            folder_id = folders[0]['id']
        else:
            # Create new folder
            file_metadata = {
                'name': folder_name,
                'mimeType': 'application/vnd.google-apps.folder',
                'parents': [parent_id]
            }
            folder = self.service.files().create(body=file_metadata, fields='id').execute()
            folder_id = folder.get('id')
            self.log(f"  📁 Created folder: {folder_name}")
        
        # Cache the result
        self.folder_cache[cache_key] = folder_id
        return folder_id
    
    def get_drive_folder_structure(self, local_path, drive_parent_id='root'):
        """
        Build folder hierarchy in Drive matching local folder structure.
        
        Recursively creates folders to match the local path structure.
        For example: "Semester-5/Notes/Math" creates all three folders.
        
        Args:
            local_path: Relative path of folders to create
            drive_parent_id: Starting parent folder ID in Drive
            
        Returns:
            String ID of the deepest folder in the hierarchy
        """
        path_parts = os.path.normpath(local_path).split(os.sep)
        current_parent = drive_parent_id
        
        # Create each folder level
        for part in path_parts:
            if part and part != '.':
                current_parent = self.get_folder_id(part, current_parent)
        
        return current_parent
    
    def file_exists_in_drive(self, filename, parent_id):
        """
        Check if a file exists in a specific Drive folder.
        
        Args:
            filename: Name of the file to search for
            parent_id: ID of the parent folder to search in
            
        Returns:
            Tuple of (file_id, modified_time) if found, or (None, None) if not found
        """
        query = f"name='{filename}' and '{parent_id}' in parents and trashed=false"
        results = self.service.files().list(
            q=query, 
            fields='files(id, name, modifiedTime)',
            pageSize=1
        ).execute()
        
        files = results.get('files', [])
        if files:
            return files[0]['id'], files[0].get('modifiedTime')
        return None, None
    
    def upload_file(self, local_file_path, drive_parent_id, file_id=None):
        """
        Upload a new file or update an existing file in Google Drive.
        
        Uses resumable uploads for reliability with large files.
        Includes automatic retry logic for temporary server errors.
        
        Args:
            local_file_path: Full path to the local file
            drive_parent_id: ID of the parent folder in Drive
            file_id: Optional ID of existing file to update
            
        Returns:
            String ID of the uploaded/updated file
        """
        filename = os.path.basename(local_file_path)
        file_size = os.path.getsize(local_file_path)
        
        # Update progress
        self.update_progress(filename, file_size)
        
        # Detect MIME type for the file
        mime_type, _ = mimetypes.guess_type(local_file_path)
        if mime_type is None:
            mime_type = 'application/octet-stream'  # Default for unknown types
        
        # Create resumable upload media
        media = MediaFileUpload(local_file_path, mimetype=mime_type, resumable=True)
        
        # Retry logic for handling temporary server errors
        max_retries = 3
        retry_delay = 2  # seconds
        
        for attempt in range(max_retries):
            try:
                if file_id:
                    # Update existing file (preserves file ID and sharing settings)
                    file = self.service.files().update(
                        fileId=file_id,
                        media_body=media
                    ).execute()
                    self.log(f"  ↻ Updated: {filename}")
                else:
                    # Create new file
                    file_metadata = {
                        'name': filename,
                        'parents': [drive_parent_id]
                    }
                    file = self.service.files().create(
                        body=file_metadata,
                        media_body=media,
                        fields='id'
                    ).execute()
                    self.log(f"  ✓ Uploaded: {filename}")
                
                return file.get('id')
                
            except HttpError as e:
                if e.resp.status in [500, 503, 504]:  # Server errors
                    if attempt < max_retries - 1:
                        self.log(f"  ⚠ Server error for {filename}, retrying in {retry_delay}s... (Attempt {attempt + 1}/{max_retries})")
                        time.sleep(retry_delay)
                        retry_delay *= 2  # Exponential backoff
                        # Recreate media object for retry
                        media = MediaFileUpload(local_file_path, mimetype=mime_type, resumable=True)
                    else:
                        self.log(f"  ❌ Failed after {max_retries} attempts: {filename}")
                        raise
                else:
                    # Other HTTP errors, don't retry
                    raise
            except Exception as e:
                # Non-HTTP errors, don't retry
                self.log(f"  ❌ Error uploading {filename}: {str(e)}")
                raise
    
    def sync_folder(self, local_folder, drive_parent_name, last_sync_date):
        """
        Synchronize a local folder to Google Drive with intelligent file handling.
        
        This is the main sync logic that:
        1. Walks through all subfolders in the local directory
        2. Creates matching folder structure in Drive
        3. Compares file modification times
        4. Uploads new files or updates changed files
        5. Skips files that haven't changed or where Drive version is newer
        
        Args:
            local_folder: Full path to local folder to sync
            drive_parent_name: Name of the root folder in Drive
            last_sync_date: datetime object - only sync files modified after this
            
        Returns:
            Tuple of (uploaded_count, updated_count, skipped_count)
        """
        self.log(f"\n{'='*60}")
        self.log(f"Starting sync for: {local_folder}")
        self.log(f"Last sync date: {last_sync_date.strftime('%Y-%m-%d %H:%M:%S')}")
        self.log(f"{'='*60}\n")
        
        # Get or create root Drive folder
        root_drive_id = self.get_folder_id(drive_parent_name, 'root')
        
        # Statistics counters
        uploaded_count = 0
        updated_count = 0
        skipped_count = 0
        
        # Walk through entire local folder tree
        for root, dirs, files in os.walk(local_folder):
            # Calculate relative path from base folder
            rel_path = os.path.relpath(root, local_folder)
            
            # Build corresponding Drive folder structure
            if rel_path == '.':
                # We're at the root level
                current_drive_parent = root_drive_id
            else:
                # Create nested folder structure in Drive
                current_drive_parent = self.get_drive_folder_structure(
                    rel_path, root_drive_id
                )
            
            # Process each file in current directory
            for filename in files:
                local_file_path = os.path.join(root, filename)
                
                # Get local file's last modification time
                file_mod_time = datetime.fromtimestamp(os.path.getmtime(local_file_path))
                
                # Only process files modified after last sync date
                if file_mod_time > last_sync_date:
                    # Check if file already exists in Drive
                    existing_file_id, drive_mod_time = self.file_exists_in_drive(
                        filename, current_drive_parent
                    )
                    
                    if existing_file_id:
                        # File exists - compare modification times
                        drive_mod_dt = datetime.fromisoformat(
                            drive_mod_time.replace('Z', '+00:00')
                        ).replace(tzinfo=None)
                        
                        if file_mod_time > drive_mod_dt:
                            # Local file is newer - update Drive version
                            self.upload_file(local_file_path, current_drive_parent, existing_file_id)
                            updated_count += 1
                        else:
                            # Drive version is newer - skip
                            self.log(f"  - Skipped (Drive version newer): {filename}")
                            skipped_count += 1
                    else:
                        # New file - upload to Drive
                        self.upload_file(local_file_path, current_drive_parent)
                        uploaded_count += 1
        
        # Print summary
        self.log(f"\n{'='*60}")
        self.log(f"✓ Sync completed!")
        self.log(f"  New files uploaded: {uploaded_count}")
        self.log(f"  Files updated: {updated_count}")
        self.log(f"  Files skipped: {skipped_count}")
        self.log(f"{'='*60}\n")
        
        return uploaded_count, updated_count, skipped_count


class DriveSyncGUI:
    """
    Graphical User Interface for the Drive Sync application.
    
    Provides an easy-to-use interface for:
    - Selecting local and Drive folders
    - Setting sync dates
    - Viewing sync history
    - Monitoring sync progress in real-time
    """
    
    def __init__(self, root):
        """
        Initialize the GUI application.
        
        Args:
            root: tkinter root window
        """
        self.root = root
        self.root.title("⚡ DRIVE SYNC // CYBERPUNK EDITION")
        self.root.geometry("1000x700")
        self.root.resizable(True, True)
        
        # Set dark background
        self.root.configure(bg=COLORS['bg_dark'])
        
        self.config = self.load_config()  # Load saved configuration
        self.syncing = False  # Flag to prevent multiple simultaneous syncs
        
        self.setup_styles()  # Configure ttk styles
        self.create_widgets()  # Build the GUI
        self.load_saved_settings()  # Load previous settings
        self.update_history_dropdown()  # Populate sync history
        
    def setup_styles(self):
        """Configure ttk widget styles for cyberpunk theme."""
        style = ttk.Style()
        style.theme_use('clam')
        
        # Configure colors
        style.configure('.',
            background=COLORS['bg_dark'],
            foreground=COLORS['text_bright'],
            fieldbackground=COLORS['bg_light'],
            bordercolor=COLORS['accent_cyan'],
            darkcolor=COLORS['bg_dark'],
            lightcolor=COLORS['bg_medium']
        )
        
        # Frame
        style.configure('TFrame', background=COLORS['bg_dark'])
        style.configure('Card.TFrame', background=COLORS['bg_medium'], relief='flat')
        
        # Label
        style.configure('TLabel',
            background=COLORS['bg_dark'],
            foreground=COLORS['text_bright'],
            font=('Segoe UI', 10)
        )
        style.configure('Title.TLabel',
            foreground=COLORS['accent_cyan'],
            font=('Segoe UI', 24, 'bold')
        )
        style.configure('Subtitle.TLabel',
            foreground=COLORS['text_dim'],
            font=('Segoe UI', 9)
        )
        style.configure('Stat.TLabel',
            foreground=COLORS['accent_pink'],
            font=('Consolas', 11, 'bold')
        )
        
        # Entry
        style.configure('TEntry',
            fieldbackground=COLORS['bg_light'],
            foreground=COLORS['text_bright'],
            bordercolor=COLORS['accent_cyan'],
            insertcolor=COLORS['accent_cyan']
        )
        
        # Button
        style.configure('TButton',
            background=COLORS['bg_medium'],
            foreground=COLORS['text_bright'],
            bordercolor=COLORS['accent_cyan'],
            focuscolor=COLORS['accent_cyan'],
            font=('Segoe UI', 10, 'bold'),
            padding=10
        )
        style.map('TButton',
            background=[('active', COLORS['accent_cyan'])],
            foreground=[('active', COLORS['bg_dark'])]
        )
        
        # Accent button
        style.configure('Accent.TButton',
            background=COLORS['accent_cyan'],
            foreground=COLORS['bg_dark'],
            font=('Segoe UI', 11, 'bold'),
            padding=12
        )
        style.map('Accent.TButton',
            background=[('active', COLORS['accent_pink'])],
            foreground=[('active', COLORS['bg_dark'])]
        )
        
        # Combobox
        style.configure('TCombobox',
            fieldbackground=COLORS['bg_light'],
            background=COLORS['bg_medium'],
            foreground=COLORS['text_bright'],
            arrowcolor=COLORS['accent_cyan']
        )
        
        # Progressbar
        style.configure('Neon.Horizontal.TProgressbar',
            background=COLORS['accent_cyan'],
            troughcolor=COLORS['bg_light'],
            bordercolor=COLORS['accent_cyan'],
            lightcolor=COLORS['accent_cyan'],
            darkcolor=COLORS['accent_cyan']
        )
        
    def load_config(self):
        """
        Load configuration from JSON file.
        
        Returns:
            Dictionary containing sync history and settings
        """
        config_path = get_script_path(CONFIG_FILE)
        if os.path.exists(config_path):
            with open(config_path, 'r') as f:
                return json.load(f)
        return {'sync_history': []}
    
    def save_config(self):
        """
        Save current configuration to JSON file.
        
        Persists sync history, folder paths, and settings between sessions.
        """
        config_path = get_script_path(CONFIG_FILE)
        with open(config_path, 'w') as f:
            json.dump(self.config, f, indent=2)
    
    def create_widgets(self):
        """Create GUI widgets"""
        # Main frame with padding
        main_frame = ttk.Frame(self.root, padding="20", style='TFrame')
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Configure grid weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(6, weight=1)
        
        # Title with glowing effect
        title_frame = ttk.Frame(main_frame, style='TFrame')
        title_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 20))
        
        title_label = ttk.Label(title_frame, text="⚡ DRIVE SYNC", style='Title.TLabel')
        title_label.pack()
        subtitle_label = ttk.Label(title_frame, text="// CYBERPUNK EDITION //", style='Subtitle.TLabel')
        subtitle_label.pack()
        
        # Input card
        input_card = ttk.Frame(main_frame, style='Card.TFrame', padding="15")
        input_card.grid(row=1, column=0, sticky=(tk.W, tk.E), pady=(0, 15))
        input_card.columnconfigure(1, weight=1)
        
        # Local folder selection
        ttk.Label(input_card, text="LOCAL FOLDER:", style='TLabel').grid(row=0, column=0, sticky=tk.W, pady=8, padx=5)
        self.local_folder_var = tk.StringVar()
        local_entry = ttk.Entry(input_card, textvariable=self.local_folder_var, width=50, style='TEntry')
        local_entry.grid(row=0, column=1, sticky=(tk.W, tk.E), pady=8, padx=5)
        ttk.Button(input_card, text="BROWSE", command=self.browse_folder, style='TButton').grid(row=0, column=2, pady=8, padx=5)
        
        # Drive folder name
        ttk.Label(input_card, text="DRIVE FOLDER:", style='TLabel').grid(row=1, column=0, sticky=tk.W, pady=8, padx=5)
        self.drive_folder_var = tk.StringVar()
        ttk.Entry(input_card, textvariable=self.drive_folder_var, width=50, style='TEntry').grid(
            row=1, column=1, sticky=(tk.W, tk.E), pady=8, padx=5, columnspan=2)
        
        # Last sync date
        ttk.Label(input_card, text="LAST SYNC:", style='TLabel').grid(row=2, column=0, sticky=tk.W, pady=8, padx=5)
        self.last_sync_var = tk.StringVar()
        ttk.Entry(input_card, textvariable=self.last_sync_var, width=50, style='TEntry').grid(
            row=2, column=1, sticky=(tk.W, tk.E), pady=8, padx=5)
        ttk.Label(input_card, text="(Optional: YYYY-MM-DD)", foreground=COLORS['text_dim'], 
                 background=COLORS['bg_medium']).grid(row=2, column=2, pady=8, padx=5)
        
        # Sync history dropdown
        ttk.Label(input_card, text="HISTORY:", style='TLabel').grid(row=3, column=0, sticky=tk.W, pady=8, padx=5)
        self.history_var = tk.StringVar()
        self.history_combo = ttk.Combobox(input_card, textvariable=self.history_var, 
                                          width=48, state='readonly', style='TCombobox')
        self.history_combo.grid(row=3, column=1, sticky=(tk.W, tk.E), pady=8, padx=5)
        self.history_combo.bind('<<ComboboxSelected>>', self.load_from_history)
        ttk.Button(input_card, text="LOAD", command=self.use_selected_history, style='TButton').grid(row=3, column=2, pady=8, padx=5)
        
        # Stats panel
        stats_card = ttk.Frame(main_frame, style='Card.TFrame', padding="15")
        stats_card.grid(row=2, column=0, sticky=(tk.W, tk.E), pady=(0, 15))
        stats_card.columnconfigure(0, weight=1)
        stats_card.columnconfigure(1, weight=1)
        stats_card.columnconfigure(2, weight=1)
        
        # Current file
        self.current_file_label = ttk.Label(stats_card, text="CURRENT FILE: —", style='Stat.TLabel')
        self.current_file_label.grid(row=0, column=0, sticky=tk.W, pady=5, padx=10)
        
        # Data uploaded
        self.data_uploaded_label = ttk.Label(stats_card, text="UPLOADED: 0 B", style='Stat.TLabel')
        self.data_uploaded_label.grid(row=0, column=2, sticky=tk.E, pady=5, padx=10)
        
        # Progress bar
        progress_frame = ttk.Frame(stats_card, style='Card.TFrame')
        progress_frame.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(10, 5))
        progress_frame.columnconfigure(0, weight=1)
        
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(progress_frame, style='Neon.Horizontal.TProgressbar',
                                           variable=self.progress_var, maximum=100, length=400)
        self.progress_bar.grid(row=0, column=0, sticky=(tk.W, tk.E), padx=10)
        
        self.progress_label = ttk.Label(stats_card, text="READY", foreground=COLORS['accent_cyan'],
                                       background=COLORS['bg_medium'], font=('Consolas', 9))
        self.progress_label.grid(row=2, column=0, columnspan=3, pady=5)
        
        # Log area
        log_frame = ttk.Frame(main_frame, style='Card.TFrame', padding="10")
        log_frame.grid(row=3, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 15))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        
        ttk.Label(log_frame, text="SYNC LOG", style='TLabel').grid(row=0, column=0, sticky=tk.W, pady=(0, 5))
        
        self.log_text = scrolledtext.ScrolledText(log_frame, height=12, state='disabled', 
                                                   wrap=tk.WORD, font=('Consolas', 9),
                                                   bg=COLORS['bg_light'], fg=COLORS['text_bright'],
                                                   insertbackground=COLORS['accent_cyan'],
                                                   selectbackground=COLORS['accent_purple'])
        self.log_text.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Buttons frame
        button_frame = ttk.Frame(main_frame, style='TFrame')
        button_frame.grid(row=4, column=0, pady=15)
        
        self.sync_button = ttk.Button(button_frame, text="▶ START SYNC", 
                                      command=self.start_sync, style='Accent.TButton')
        self.sync_button.pack(side=tk.LEFT, padx=10)
        
        ttk.Button(button_frame, text="CLEAR LOG", command=self.clear_log, style='TButton').pack(side=tk.LEFT, padx=10)
        
        # Status bar
        status_frame = ttk.Frame(main_frame, style='Card.TFrame', padding="10")
        status_frame.grid(row=5, column=0, sticky=(tk.W, tk.E))
        
        self.status_var = tk.StringVar(value="⚡ READY TO SYNC")
        status_label = ttk.Label(status_frame, textvariable=self.status_var, 
                               foreground=COLORS['success'], background=COLORS['bg_medium'],
                               font=('Consolas', 10, 'bold'))
        status_label.pack()
    
    def browse_folder(self):
        """
        Open folder browser dialog for selecting local folder.
        """
        folder = filedialog.askdirectory()
        if folder:
            self.local_folder_var.set(folder)
    
    def update_history_dropdown(self):
        """
        Update the sync history dropdown with recent sync operations.
        
        Formats history entries to show:
        - Local folder name
        - Drive folder name (if different)
        - Sync date and time
        
        Shows last 10 syncs in reverse chronological order.
        """
        sync_history = self.config.get('sync_history', [])
        if sync_history:
            # Create display strings for dropdown
            history_items = []
            for entry in reversed(sync_history[-10:]):  # Show last 10 syncs
                local = os.path.basename(entry['local_folder'])
                drive = entry['drive_folder']
                date = entry['sync_date']
                # Format: "LocalFolder → DriveFolder → Date" or "FolderName → Date" if same
                if local == drive:
                    display = f"{local} → {date}"
                else:
                    display = f"{local} → {drive} → {date}"
                history_items.append(display)
            
            self.history_combo['values'] = history_items
            if history_items:
                self.history_combo.current(0)  # Select most recent
    
    def load_from_history(self, event=None):
        """
        Load sync date when user selects from history dropdown.
        
        Args:
            event: tkinter event (unused but required for binding)
        """
        selected = self.history_var.get()
        if not selected:
            return
        
        # Parse the display string to extract the date (always last part)
        parts = selected.split(' → ')
        date = parts[-1]  # Last part is always the date
        self.last_sync_var.set(date)
    
    def use_selected_history(self):
        """
        Load complete sync configuration from selected history entry.
        
        Populates local folder, Drive folder, and sync date from the
        selected history entry, making it easy to re-sync the same folders.
        """
        selected = self.history_var.get()
        if not selected:
            messagebox.showinfo("No Selection", "Please select a previous sync from the dropdown.")
            return
        
        sync_history = self.config.get('sync_history', [])
        # Find the matching entry (reverse index since dropdown shows reversed list)
        selected_index = len(sync_history) - 1 - self.history_combo.current()
        
        if 0 <= selected_index < len(sync_history):
            entry = sync_history[selected_index]
            # Load all settings from history
            self.local_folder_var.set(entry['local_folder'])
            self.drive_folder_var.set(entry['drive_folder'])
            self.last_sync_var.set(entry['sync_date'])
            self.log_message(f"✓ Loaded sync: {entry['local_folder']} → {entry['drive_folder']}")
    
    def load_saved_settings(self):
        r"""
        Load previously saved settings from configuration file.
        
        Sets default folder to D:\KS-Documents\College if no saved settings exist.
        Otherwise loads the last used folder paths.
        """
        # Set default folder if nothing saved
        if 'local_folder' in self.config:
            self.local_folder_var.set(self.config['local_folder'])
        else:
            # Default folder for KS College documents
            default_folder = r"D:\KS-Documents\College"
            if os.path.exists(default_folder):
                self.local_folder_var.set(default_folder)
        
        if 'drive_folder' in self.config:
            self.drive_folder_var.set(self.config['drive_folder'])
        if 'last_sync_date' in self.config:
            self.last_sync_var.set(self.config['last_sync_date'])
    
    def get_folder_stats(self, folder_path, last_sync_date=None):
        """
        Calculate statistics about files in folder that will be synced.
        
        Args:
            folder_path: Path to the local folder
            last_sync_date: Optional datetime - only count files modified after this
            
        Returns:
            Dictionary with file_count, total_size, and folder_count
        """
        file_count = 0
        total_size = 0
        folder_count = 0
        
        for root, dirs, files in os.walk(folder_path):
            folder_count += len(dirs)
            for filename in files:
                file_path = os.path.join(root, filename)
                try:
                    # Check if file should be included
                    if last_sync_date is None:
                        # Include all files
                        file_count += 1
                        total_size += os.path.getsize(file_path)
                    else:
                        # Only count files modified after last sync
                        file_mod_time = datetime.fromtimestamp(os.path.getmtime(file_path))
                        if file_mod_time > last_sync_date:
                            file_count += 1
                            total_size += os.path.getsize(file_path)
                except (OSError, PermissionError):
                    # Skip files we can't access
                    continue
        
        return {
            'file_count': file_count,
            'total_size': total_size,
            'folder_count': folder_count
        }
    
    def format_size(self, size_bytes):
        """
        Format bytes into human-readable size.
        
        Args:
            size_bytes: Size in bytes
            
        Returns:
            Formatted string like "1.5 GB"
        """
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.2f} PB"
    
    def clear_log(self):
        """
        Clear all text from the log area.
        """
        self.log_text.config(state='normal')
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state='disabled')
    
    def log_message(self, message):
        """
        Add a message to the log text area with auto-scroll.
        
        Args:
            message: String message to display in the log
        """
        self.log_text.config(state='normal')  # Enable editing
        self.log_text.insert(tk.END, message + '\n')
        self.log_text.see(tk.END)  # Auto-scroll to bottom
        self.log_text.config(state='disabled')  # Disable editing
        self.root.update_idletasks()  # Force GUI update
    
    def update_progress_display(self, current_file, total_uploaded):
        """
        Update the progress display with current file and upload stats.
        
        Args:
            current_file: Name of file currently being uploaded
            total_uploaded: Total bytes uploaded so far
        """
        # Update current file label
        if len(current_file) > 40:
            display_name = current_file[:37] + "..."
        else:
            display_name = current_file
        self.current_file_label.config(text=f"CURRENT: {display_name}")
        
        # Update data uploaded label
        self.data_uploaded_label.config(text=f"UPLOADED: {self.format_size(total_uploaded)}")
        
        self.root.update_idletasks()
    
    def validate_inputs(self):
        """
        Validate all user inputs before starting sync.
        
        Checks:
        - Local folder path is provided and exists
        - Drive folder name is provided
        - Sync date format (if provided)
        
        Returns:
            Boolean indicating whether inputs are valid
        """
        local_folder = self.local_folder_var.get()
        drive_folder = self.drive_folder_var.get()
        last_sync = self.last_sync_var.get()
        
        # Validate local folder
        if not local_folder:
            messagebox.showerror("Error", "Please select a local folder")
            return False
        
        if not os.path.exists(local_folder):
            messagebox.showerror("Error", "Local folder does not exist")
            return False
        
        # Validate Drive folder name
        if not drive_folder:
            messagebox.showerror("Error", "Please enter Drive folder name")
            return False
        
        # Validate sync date format if provided (empty is OK - means sync all)
        if last_sync:
            try:
                if len(last_sync) == 10:
                    datetime.strptime(last_sync, '%Y-%m-%d')
                else:
                    datetime.strptime(last_sync, '%Y-%m-%d %H:%M:%S')
            except ValueError:
                messagebox.showerror("Error", "Invalid date format. Use YYYY-MM-DD or YYYY-MM-DD HH:MM:SS")
                return False
        
        return True
    
    def start_sync(self):
        """
        Initiate the sync process in a separate thread.
        
        Validates inputs, shows confirmation dialog with stats,
        saves settings, and starts sync in background.
        """
        if self.syncing:
            messagebox.showwarning("Already Syncing", "A sync operation is already in progress")
            return
        
        if not self.validate_inputs():
            return
        
        # Get inputs
        local_folder = self.local_folder_var.get()
        drive_folder = self.drive_folder_var.get()
        last_sync_input = self.last_sync_var.get()
        
        # Parse date or use very old date if empty (to sync everything)
        if last_sync_input:
            try:
                if len(last_sync_input) == 10:
                    last_sync_date = datetime.strptime(last_sync_input, '%Y-%m-%d')
                else:
                    last_sync_date = datetime.strptime(last_sync_input, '%Y-%m-%d %H:%M:%S')
                sync_mode = "Incremental Sync"
            except ValueError:
                messagebox.showerror("Error", "Invalid date format")
                return
        else:
            # Empty date = sync everything (use year 1900)
            last_sync_date = datetime(1900, 1, 1)
            sync_mode = "Full Sync (All Files)"
        
        # Calculate folder statistics
        self.status_var.set("⚙ Calculating folder statistics...")
        self.progress_label.config(text="ANALYZING FILES...")
        self.root.update()
        
        stats = self.get_folder_stats(local_folder, last_sync_date)
        
        # Build confirmation message
        confirmation_msg = f"""
═══════════════════════════════════════════
SYNC CONFIRMATION
═══════════════════════════════════════════

Local Folder:
  {local_folder}

Drive Folder:
  {drive_folder}

Sync Mode:
  {sync_mode}

Last Sync Date:
  {last_sync_input if last_sync_input else 'None (syncing all files)'}

Files to Process:
  • Total Files: {stats['file_count']:,}
  • Total Size: {self.format_size(stats['total_size'])}
  • Folders: {stats['folder_count']:,}

═══════════════════════════════════════════

Do you want to proceed with this sync?
"""
        
        # Show confirmation dialog
        response = messagebox.askyesno(
            "Confirm Sync",
            confirmation_msg,
            icon='question'
        )
        
        if not response:
            self.status_var.set("⚡ READY TO SYNC")
            self.progress_label.config(text="CANCELLED")
            return
        
        # Save current settings for next time
        self.config['local_folder'] = local_folder
        self.config['drive_folder'] = drive_folder
        self.save_config()
        
        # Store stats for progress calculation
        self.total_files_to_sync = stats['file_count']
        self.files_processed = 0
        
        # Update UI state
        self.syncing = True
        self.sync_button.config(state='disabled', text="⏸ SYNCING...")
        self.status_var.set("⚙ SYNCING IN PROGRESS")
        self.progress_label.config(text="STARTING SYNC...")
        self.progress_var.set(0)
        self.clear_log()
        
        # Store the date for the sync thread
        self.current_sync_date = last_sync_date
        
        # Run sync in separate thread to keep GUI responsive
        sync_thread = threading.Thread(target=self.run_sync)
        sync_thread.daemon = True  # Thread will exit when main program exits
        sync_thread.start()
    
    def update_progress_callback(self, current_file, total_uploaded):
        """
        Callback for progress updates from sync engine.
        
        Args:
            current_file: Name of file being processed
            total_uploaded: Total bytes uploaded
        """
        self.files_processed += 1
        
        # Update progress bar
        if self.total_files_to_sync > 0:
            progress_percent = (self.files_processed / self.total_files_to_sync) * 100
            self.progress_var.set(progress_percent)
            self.progress_label.config(text=f"PROGRESS: {self.files_processed}/{self.total_files_to_sync} FILES")
        
        # Update display
        self.update_progress_display(current_file, total_uploaded)
    
    def run_sync(self):
        """
        Execute the actual sync operation.
        
        This runs in a separate thread to avoid blocking the GUI.
        Handles authentication, syncing, error handling, and updating
        the sync history.
        """
        try:
            # Get user inputs
            local_folder = self.local_folder_var.get()
            drive_folder = self.drive_folder_var.get()
            
            # Use the date from start_sync (already parsed)
            last_sync_date = self.current_sync_date
            
            # Create syncer with callbacks for logging and progress
            syncer = DriveSync(
                log_callback=self.log_message,
                progress_callback=self.update_progress_callback
            )
            
            self.log_message("🔐 Authenticating with Google Drive...")
            syncer.authenticate()
            
            # Run the sync operation
            uploaded, updated, skipped = syncer.sync_folder(
                local_folder, drive_folder, last_sync_date
            )
            
            # Save current timestamp as last sync date
            current_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            self.config['last_sync_date'] = current_date
            
            # Add to sync history
            if 'sync_history' not in self.config:
                self.config['sync_history'] = []
            
            # Create history entry with full details
            sync_entry = {
                'local_folder': local_folder,
                'drive_folder': drive_folder,
                'sync_date': current_date,
                'uploaded': uploaded,
                'updated': updated,
                'skipped': skipped
            }
            
            # Remove any existing entry for this folder combination (avoid duplicates)
            self.config['sync_history'] = [
                entry for entry in self.config['sync_history']
                if not (entry['local_folder'] == local_folder and entry['drive_folder'] == drive_folder)
            ]
            
            # Add new entry at the end
            self.config['sync_history'].append(sync_entry)
            
            # Keep only last 20 entries to prevent file bloat
            if len(self.config['sync_history']) > 20:
                self.config['sync_history'] = self.config['sync_history'][-20:]
            
            # Save configuration and update UI
            self.save_config()
            self.update_history_dropdown()
            
            # Complete progress bar
            self.progress_var.set(100)
            self.progress_label.config(text="✓ SYNC COMPLETE", foreground=COLORS['success'])
            
            # Update status bar and show success message
            self.status_var.set(f"✓ SYNC COMPLETE // ↑{uploaded} NEW // ↻{updated} UPDATED // ⊘{skipped} SKIPPED")
            messagebox.showinfo("Success", 
                              f"Sync completed successfully!\n\n"
                              f"New files: {uploaded}\n"
                              f"Updated files: {updated}\n"
                              f"Skipped files: {skipped}",
                              icon='info')
            
        except FileNotFoundError as e:
            # Handle missing credentials file
            self.log_message(f"\n❌ Error: {str(e)}")
            self.status_var.set("❌ ERROR: CREDENTIALS NOT FOUND")
            self.progress_label.config(text="ERROR", foreground=COLORS['error'])
            messagebox.showerror("Error", str(e))
        except Exception as e:
            # Handle any other errors
            self.log_message(f"\n❌ Error: {str(e)}")
            self.status_var.set("❌ SYNC FAILED")
            self.progress_label.config(text="FAILED", foreground=COLORS['error'])
            messagebox.showerror("Error", f"An error occurred: {str(e)}")
        finally:
            # Always re-enable the sync button
            self.syncing = False
            self.sync_button.config(state='normal', text="▶ START SYNC")
            if not self.syncing:
                self.current_file_label.config(text="CURRENT FILE: —")


def main():
    """
    Main entry point for the application.
    
    Creates and runs the tkinter GUI application.
    """
    root = tk.Tk()
    app = DriveSyncGUI(root)
    root.mainloop()


if __name__ == '__main__':
    main()
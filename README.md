# Google Drive Sync Tool

A desktop application built with Python and Tkinter that synchronizes local folders with Google Drive using the Google Drive API.

Unlike a simple uploader, the application performs intelligent incremental synchronization by comparing modification timestamps, preserving the original folder hierarchy, and updating only changed files.

---

## Features

- OAuth2 authentication with Google Drive
- Incremental synchronization
- Preserves folder hierarchy
- Updates only modified files
- Automatic duplicate detection
- Retry mechanism for failed uploads
- Sync history management
- Configuration persistence
- Live progress tracking
- Desktop GUI built with Tkinter

---

## Tech Stack

- Python
- Tkinter
- Google Drive API
- OAuth 2.0

---

## Project Structure

```
sync_drive_gui.py
README.md
requirements.txt
.gitignore
```

---

## Installation

```bash
git clone https://github.com/kushaagrasood/google-drive-sync.git

cd google-drive-sync

pip install -r requirements.txt
```

Download your Google Drive API credentials from Google Cloud Console and place them in the project directory as:

```
credentials.json
```

Run

```bash
python sync_drive_gui.py
```

---

## How it Works

1. Authenticate using Google OAuth.
2. Select a local folder.
3. Specify the destination Google Drive folder.
4. Optionally provide the previous synchronization date.
5. The application uploads only newly added or modified files while preserving the complete directory structure.

---

## Future Improvements

- Bidirectional synchronization
- File deletion synchronization
- Multi-threaded uploads
- Conflict resolution
- Scheduled automatic backups

---

## License

MIT
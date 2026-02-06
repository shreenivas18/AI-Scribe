import os
import shutil

whitelist = {
    'app.py',
    'requirements.txt',
    '.env',
    '.env.example',
    'static',
    'templates',
    'README.md',
    '.venv',
    '.venv_fixed',
    '.venv_new',
    'cleanup.py'
}

backup_dir = '_legacy_libs'
os.makedirs(backup_dir, exist_ok=True)

for item in os.listdir('.'):
    if item in whitelist or item == backup_dir:
        continue
    
    # Skip if it is one of the venv folders (just in case they were missed in whitelist or new ones created)
    if item.startswith('.venv'):
        continue

    # Move to backup
    try:
        dest = os.path.join(backup_dir, item)
        print(f"Moving {item} to {dest}")
        shutil.move(item, dest)
    except Exception as e:
        print(f"Failed to move {item}: {e}")

print("Cleanup complete.")

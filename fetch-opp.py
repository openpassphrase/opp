import json
import os

import requests

ACCESS_TOKEN = "REPLACE_ME"
DROPBOX_PATH = "/opp.db"  # Must start with a '/'
LOCAL_PATH = "/opt/opp/opp.db"

url = "https://content.dropboxapi.com/2/files/download"

headers = {
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "Dropbox-API-Arg": json.dumps({"path": DROPBOX_PATH}),
}

response = requests.post(url, headers=headers)

if response.status_code == 200:
    # Create the file owner-read/write only from the start (the mode below
    # only applies to newly created files), then chmod to also cover a
    # pre-existing file that had looser permissions.
    fd = os.open(LOCAL_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(response.content)
    os.chmod(LOCAL_PATH, 0o600)
    print(f"Downloaded successfully to {LOCAL_PATH}")
else:
    print(f"Error {response.status_code}: {response.text}")

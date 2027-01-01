#!/usr/bin/env bash
# Creates the Terraform, flows, dbt and chatbot key pairs in ~/.snowflake/keys, outside this repo, and writes
# bootstrap.local.sql with the Terraform public key filled in. Never overwrites an existing key.
set -euo pipefail
umask 077

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
home="$HOME"
if [[ -n "${WSL_DISTRO_NAME:-}" ]]; then
  # Terraform and Python run on Windows, so use the Windows home folder instead of the Linux one.
  home="$(wslpath "$(cd /mnt/c && cmd.exe /c 'echo %USERPROFILE%' | tr -d '\r')")"
fi
keys="$home/.snowflake/keys"
mkdir -p "$keys"

create_key() {
  local name="$1" passphrase again
  if [[ -e "$keys/$name.p8" ]]; then
    echo "$name: key already exists, keeping it"
    return
  fi

  while true; do
    read -rsp "Choose a passphrase for the $name key (letters and digits, 12 or more): " passphrase
    echo
    if [[ ! "$passphrase" =~ ^[A-Za-z0-9]{12,}$ ]]; then
      echo "Use only letters and digits, and at least 12 of them."
      continue
    fi
    read -rsp "Type it again: " again
    echo
    [[ "$passphrase" == "$again" ]] && break
    echo "They did not match."
  done

  # The unencrypted key only passes through the pipe and is never written to disk.
  openssl genrsa 2048 2>/dev/null |
    KEY_PASSPHRASE="$passphrase" openssl pkcs8 -topk8 -v2 aes-256-cbc \
      -passout env:KEY_PASSPHRASE -out "$keys/$name.p8.new"
  KEY_PASSPHRASE="$passphrase" openssl rsa -in "$keys/$name.p8.new" \
    -passin env:KEY_PASSPHRASE -pubout -out "$keys/$name.pub" 2>/dev/null
  mv "$keys/$name.p8.new" "$keys/$name.p8"
  echo "$name: key created"
}

create_key terraform
create_key flows
create_key dbt
create_key chatbot

public_key="$(grep -v -- '-----' "$keys/terraform.pub" | tr -d '\r\n')"
sed "s|<PASTE TERRAFORM PUBLIC KEY>|$public_key|" "$here/bootstrap.sql" > "$here/bootstrap.local.sql"

echo
echo "Keys are in $keys. Save the passphrases in a password manager."
echo "Next: run everything in Snowflake/bootstrap.local.sql in Snowsight."

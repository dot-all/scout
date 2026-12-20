#!/bin/sh
# Consistent snapshot of every Scout database plus its secrets and documents.
# Usage: deploy/backup.sh DATA_DIR DEST_DIR
set -eu

data_dir=${1:?usage: backup.sh DATA_DIR DEST_DIR}
dest_root=${2:?usage: backup.sh DATA_DIR DEST_DIR}
dest="$dest_root/scout-$(date +%Y%m%d-%H%M%S)"

mkdir -p "$dest"
find "$data_dir" -name '*.db' | while read -r db; do
    relative=${db#"$data_dir"/}
    mkdir -p "$dest/$(dirname "$relative")"
    sqlite3 "$db" ".backup '$dest/$relative'"
done
for extra in secrets.key secrets.enc; do
    [ -f "$data_dir/$extra" ] && cp -p "$data_dir/$extra" "$dest/"
done
find "$data_dir" -name 'secrets.*' -path '*/orgs/*' | while read -r file; do
    relative=${file#"$data_dir"/}
    mkdir -p "$dest/$(dirname "$relative")"
    cp -p "$file" "$dest/$relative"
done
for documents in "$data_dir/documents" "$data_dir"/orgs/*/documents; do
    [ -d "$documents" ] || continue
    relative=${documents#"$data_dir"/}
    mkdir -p "$dest/$(dirname "$relative")"
    cp -pR "$documents" "$dest/$relative"
done
chmod -R go-rwx "$dest"
echo "$dest"

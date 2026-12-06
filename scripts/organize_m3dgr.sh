#!/usr/bin/env bash
# Sorts downloaded M3DGR files into RATdata/m3dgr/<sequence>/ and verifies each bag.
# Picks files up from the RATdata folder itself and from ~/Downloads.
# Run on the laptop (not in the container), any time, as often as you like:
#     bash organize_m3dgr.sh
# Expects browser downloads named <sequence>.bag and <sequence>.txt (ground truth).

DEST="/media/$USER/One Touch/RATdata/m3dgr"
SOURCES=("/media/$USER/One Touch/RATdata" "$HOME/Downloads")

# sequence  SHA256 (from M3DGR checksums.txt)
SEQS=(
  "Dynamic01      A32001BE0F59E04B1822A3B57B2A082141525D45CE0653E2C091BADF4363D7F0"
  "Dynamic02      251BB3E9995737164327C1E4B7F380AB4C39AD69D9DB2A095D6ED74C7641CFA9"
  "Occlusion01    0731F4F465D1C61C790736C08BE1ABB146832B8376E23AA21FCA552DF380399C"
  "Occlusion02    8609926A8C3BF243B4F29FC3F5BCC9339226B777CFA88F575414FC5AE3AF218D"
  "Varying-illu01 0B7512F9826074A29A4AEA72ECD46C0BB031E4B80C9C94ECE7CE44E7C06BD472"
  "Varying-illu02 73E78A0DEDD0C039EC3BB1E0D236AB1C737EEB3213297ACAB1CC336AA51A430D"
  "Dark03         057DFCB655900D69BFFDD11245A1D9F423089BDF180F07B30AF74548BED98F1E"
  "Dark04         3EC1A5460B0A7B025FB9029A4A56D8DCC7978FB457B0CDF2C2E480B97D316240"
)

[ -d "/media/$USER/One Touch/RATdata" ] || { echo "Seagate drive not mounted."; exit 1; }

printf "%-15s %-10s %-10s %s\n" "SEQUENCE" "BAG" "GT" "CHECKSUM"
for entry in "${SEQS[@]}"; do
  read -r SEQ SUM <<<"$entry"
  DIR="$DEST/$SEQ"
  mkdir -p "$DIR"

  # move bag and ground truth into the sequence folder (only fully downloaded files)
  for SRC in "${SOURCES[@]}"; do
    if [ -f "$SRC/$SEQ.bag" ] && [ ! -f "$SRC/$SEQ.bag.part" ]; then mv "$SRC/$SEQ.bag" "$DIR/"; fi
    if [ -f "$SRC/$SEQ.txt" ] && [ ! -f "$SRC/$SEQ.txt.part" ]; then mv "$SRC/$SEQ.txt" "$DIR/GT_$SEQ.txt"; fi
  done

  # Varying-illu02 ground truth is hosted in the M3DGR GitHub repository
  if [ "$SEQ" = "Varying-illu02" ] && [ ! -f "$DIR/GT_$SEQ.txt" ]; then
    wget -q -O "$DIR/GT_$SEQ.txt" "https://raw.githubusercontent.com/sjtuyinjie/M3DGR/main/Varying-illu02.txt" \
      || rm -f "$DIR/GT_$SEQ.txt"
  fi

  BAG="missing"; GT="missing"; CHK="-"
  [ -f "$DIR/GT_$SEQ.txt" ] && GT="ok"
  if [ -f "$DIR/$SEQ.bag" ]; then
    BAG="ok"
    if [ -f "$DIR/.checksum_ok" ]; then
      CHK="OK (checked before)"
    elif sha256sum "$DIR/$SEQ.bag" | grep -qi "$SUM"; then
      CHK="OK"; touch "$DIR/.checksum_ok"
    else
      CHK="WRONG - download again"
    fi
  fi
  printf "%-15s %-10s %-10s %s\n" "$SEQ" "$BAG" "$GT" "$CHK"
done
echo
df -h "$DEST" | tail -1 | awk '{print "Free on Seagate drive: " $4}'

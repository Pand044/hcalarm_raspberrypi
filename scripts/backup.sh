#!/bin/bash
set -e
cd ~/HCalarm
mkdir -p ~/backups
STAMP=$(date +%Y%m%d-%H%M)

# salinan database yang aman (konsisten walau server sedang jalan)
sqlite3 hcalarm.db ".backup '/tmp/hcalarm-$STAMP.db'"

tar czf ~/backups/hcalarm-$STAMP.tar.gz \
  --exclude=venv --exclude=__pycache__ --exclude=hcalarm.db \
  -C ~ HCalarm -C /tmp hcalarm-$STAMP.db
rm /tmp/hcalarm-$STAMP.db
chmod 600 ~/backups/hcalarm-$STAMP.tar.gz

# simpan 14 backup terbaru
ls -1t ~/backups/hcalarm-*.tar.gz | tail -n +8 | xargs -r rm

#!/usr/bin/env bash
set -euo pipefail

# Backup seguro do SQLite usando o comando online ".backup" (nao corrompe com o app rodando)
DB_PATH="/opt/sigame/data/sigame_turma.db"
BACKUP_DIR="/opt/sigame/backups"
KEEP_DAYS=14

mkdir -p "$BACKUP_DIR"

if [[ -f "$DB_PATH" ]]; then
  STAMP="$(date +%Y-%m-%d_%H-%M-%S)"
  TARGET="$BACKUP_DIR/sigame_turma_$STAMP.db"
  sqlite3 "$DB_PATH" ".backup '$TARGET'"
  gzip -f "$TARGET"
  find "$BACKUP_DIR" -name "sigame_turma_*.db.gz" -mtime +"$KEEP_DAYS" -delete
  echo "[$STAMP] Backup concluido: $TARGET.gz"
else
  echo "Banco ainda nao existe em $DB_PATH"
fi

#!/usr/bin/env bash
set -euo pipefail

# Instalador do SIGAME para MXQ Pro (Armbian / Debian / Ubuntu)
APP_DIR="/opt/sigame"
DATA_DIR="/opt/sigame/data"
BACKUP_DIR="/opt/sigame/backups"
ENV_FILE="/etc/sigame.env"

if [[ $EUID -ne 0 ]]; then
  echo "Execute como root: sudo bash deploy/install.sh"
  exit 1
fi

echo "==> [1/6] Atualizando sistema e instalando dependencias..."
apt-get update
apt-get install -y python3 python3-venv python3-pip sqlite3 curl gnupg debian-keyring debian-archive-keyring apt-transport-https

echo "==> [2/6] Instalando Caddy (Proxy Reverso + HTTPS automatico)..."
if ! command -v caddy >/dev/null 2>&1; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | tee /etc/apt/sources.list.d/caddy-stable.list
  apt-get update
  apt-get install -y caddy
fi

echo "==> [3/6] Copiando arquivos do SIGAME para $APP_DIR..."
mkdir -p "$APP_DIR" "$DATA_DIR" "$BACKUP_DIR"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cp -r "$SCRIPT_DIR/app" "$SCRIPT_DIR/static" "$SCRIPT_DIR/requirements.txt" "$SCRIPT_DIR/deploy" "$APP_DIR/"

echo "==> [4/6] Criando ambiente virtual Python e instalando pacotes..."
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

if [[ ! -f "$ENV_FILE" ]]; then
  read -r -p "Digite o codigo de convite da turma (padrao: ADS-FATEC-FRANCA): " INVITE_INPUT
  INVITE_CODE="${INVITE_INPUT:-ADS-FATEC-FRANCA}"
  cat > "$ENV_FILE" <<EOF
SIGAME_INVITE_CODE=$INVITE_CODE
SIGAME_DB_PATH=$DATA_DIR/sigame_turma.db
EOF
  chmod 600 "$ENV_FILE"
fi

echo "==> [5/6] Configurando servico systemd (sigame.service)..."
cp "$APP_DIR/deploy/sigame.service" /etc/systemd/system/sigame.service
systemctl daemon-reload
systemctl enable sigame
systemctl restart sigame

echo "==> [6/6] Configurando backup diario do SQLite (03:00)..."
chmod +x "$APP_DIR/deploy/backup.sh"
CRON_LINE="0 3 * * * /opt/sigame/deploy/backup.sh >> /var/log/sigame-backup.log 2>&1"
(crontab -l 2>/dev/null | grep -v "sigame/deploy/backup.sh"; echo "$CRON_LINE") | crontab -

echo ""
echo "============================================================"
echo "SIGAME instalado com sucesso!"
echo "Status do servico: systemctl status sigame"
echo "Proximo passo: configure /etc/caddy/Caddyfile (veja deploy/Caddyfile)"
echo "e reinicie o Caddy: systemctl restart caddy"
echo "============================================================"

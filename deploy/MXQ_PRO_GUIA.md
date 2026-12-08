# Guia Completo: Instalando o SIGAME no MXQ Pro 4K 5G

Este guia transforma o seu **MXQ Pro 4K 5G** em um servidor Linux dedicado para rodar o **SIGAME** para os 10 alunos da sala.

---

## 1. Descobrir qual chip está dentro do seu MXQ Pro

O nome "MXQ Pro 4K 5G" é usado por vários fabricantes com placas diferentes. Antes de baixar o Linux (Armbian), descubra o processador real:

1. Ligue o aparelho no Android atual e instale o app **CPU-Z** (ou **AIDA64**), **ou** abra a carcaça (4 parafusos embaixo dos pés de borracha) e leia o nome gravado no chip principal:
   - **Amlogic** (`S905W`, `S905L`, `S905X`): excelente suporte com Armbian (`ophub/amlogic-s9xxx-armbian`).
   - **Allwinner** (`H3`, `H313`, `H616`): funciona com Armbian comunitário para Allwinner (se for `H3` 32-bit, pode exigir mais paciência na instalação de pacotes Python).
   - **Rockchip** (`RK3228A`, `RK3229`): suporte mais limitado (Armbian/Linux comunitário específico para `rk322x`).

---

## 2. Gravar o Armbian no cartão SD (ou pendrive)

1. Baixe a imagem do **Armbian (Debian Bookworm ou Ubuntu Noble, versão CLI/Server sem interface gráfica)** compatível com o seu chip.
2. No Windows, grave a imagem em um cartão SD bom (Classe 10, mínimo 8 GB) usando **Rufus** ou **balenaEtcher**.
3. **Importante (DTB):** dependendo da imagem, edite o arquivo `uEnv.txt` ou `extlinux/extlinux.conf` na partição de boot do cartão SD para apontar para o `.dtb` da sua placa (ex.: `meson-gxl-s905w-p281.dtb` no caso do S905W).

---

## 3. Dar boot pelo cartão SD (botão de reset)

1. Conecte o **cabo de rede (Ethernet)** no MXQ Pro (evita dor de cabeça caso o Wi-Fi não tenha driver no primeiro boot).
2. Insira o cartão SD com o aparelho desligado.
3. Com um palito de dente, **pressione e segure o botão de reset** que fica no fundo do conector **AV** (saída de áudio P2).
4. Sem soltar o botão, ligue a fonte de energia. Segure por cerca de 5 a 10 segundos até aparecer a tela de boot do Linux e depois solte.
5. No primeiro boot, crie a senha de `root` e um usuário comum, ou descubra o IP do aparelho no roteador e acesse via SSH do seu PC:
   ```powershell
   ssh root@IP_DO_MXQ_PRO
   ```
6. *(Opcional recomendado)*: se quiser mais velocidade e não desgastar o cartão SD, depois que tudo estiver funcionando no SD você pode rodar `armbian-install` para gravar na memória interna (eMMC) — **faça isso só depois de testar que o sistema sobe perfeitamente pelo SD**.

---

## 4. Instalar o SIGAME no MXQ Pro

Copie a pasta `SIGAME` para o MXQ Pro (ou clone do seu GitHub privado quando subir) e execute:

```bash
cd SIGAME
sudo bash deploy/install.sh
```

O script `install.sh` faz tudo automaticamente:
- Instala Python 3, `venv`, SQLite e **Caddy**.
- Copia o projeto para `/opt/sigame`.
- Cria `/etc/sigame.env` pedindo o **código de convite da turma** (`SIGAME_INVITE_CODE`).
- Registra e inicia o serviço `sigame.service` no `systemd` (sobe sozinho se acabar a luz).
- Configura um backup diário automático às 03:00 (`/opt/sigame/deploy/backup.sh`) mantendo os últimos 14 dias em `/opt/sigame/backups`.

Para acompanhar os logs em tempo real:
```bash
journalctl -u sigame -f
```

---

## 5. Como os 10 alunos vão acessar (com HTTPS para GPS funcionar)

Navegadores de celular **só liberam GPS e Notificações em `https://`**. Existem 2 jeitos fáceis:

### Caminho A — Cloudflare Tunnel (Funciona mesmo com CGNAT da operadora — Mais fácil!)
A maioria das operadoras no Brasil usa CGNAT e bloqueia abrir portas no roteador. Com o **Cloudflare Tunnel** (plano gratuito, se tiver um domínio barato, ou via Quick Tunnel para testes), você não precisa abrir nenhuma porta no roteador e já ganha HTTPS automático apontando para `http://127.0.0.1:8000`.

### Caminho B — DuckDNS + Caddy (Se sua internet NÃO tiver CGNAT)
1. Crie um subdomínio grátis em `duckdns.org` (ex.: `sigame-franca.duckdns.org`) apontando para o seu IP público.
2. No roteador da sua casa, redirecione as portas **80** e **443** para o IP local do MXQ Pro.
3. Edite `/etc/caddy/Caddyfile` usando a **Opção 1** de `deploy/Caddyfile` e reinicie:
   ```bash
   sudo systemctl restart caddy
   ```
   O Caddy gera e renova o certificado HTTPS (Let's Encrypt) automaticamente!

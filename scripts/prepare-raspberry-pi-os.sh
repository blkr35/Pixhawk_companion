#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "À exécuter avec sudo." >&2
  exit 1
fi

BOOT_DIR="/boot/firmware"
[[ -d "${BOOT_DIR}" ]] || BOOT_DIR="/boot"
CONFIG_TXT="${BOOT_DIR}/config.txt"
CMDLINE_TXT="${BOOT_DIR}/cmdline.txt"

cp -a "${CONFIG_TXT}" "${CONFIG_TXT}.bak"
cp -a "${CMDLINE_TXT}" "${CMDLINE_TXT}.bak"

if grep -q '^enable_uart=' "${CONFIG_TXT}"; then
  sed -i 's/^enable_uart=.*/enable_uart=1/' "${CONFIG_TXT}"
else
  echo "enable_uart=1" >> "${CONFIG_TXT}"
fi

sed -i 's/console=serial0,[0-9]*//g' "${CMDLINE_TXT}"

systemctl disable --now serial-getty@ttyAMA0.service 2>/dev/null || true
systemctl disable --now serial-getty@ttyS0.service 2>/dev/null || true

if [[ -n "${SUDO_USER:-}" ]]; then
  usermod -aG dialout "${SUDO_USER}"
fi

echo "UART activée (enable_uart=1), console série désactivée."
echo "Sauvegardes : ${CONFIG_TXT}.bak et ${CMDLINE_TXT}.bak"
echo "Redémarrez le Raspberry Pi pour appliquer la configuration."

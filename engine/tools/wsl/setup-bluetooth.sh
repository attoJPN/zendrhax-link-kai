#!/bin/sh
# Prepara el Bluetooth dentro de WSL para emparejar con el SDK oficial.
# Se ejecuta como root, con el adaptador ya pasado a WSL (usbipd attach).
#
#   sh setup-bluetooth.sh [firmware...]
#
# Cada argumento es un archivo de firmware que se sabe que el adaptador pide
# (ruta dentro de linux-firmware, p. ej. rtl_bt/rtl8852cu_fw_v2.bin). Sin
# argumentos, o si falta alguno, se mira qué pide el núcleo y se descarga de
# kernel.org solo eso.
#
# Códigos de salida: 0 listo; 10 no se pudieron instalar o actualizar los paquetes;
# 11 este núcleo de WSL no trae el controlador btusb; 12 el adaptador no
# apareció; 13 el servicio de Bluetooth no arrancó.
set -u
export DEBIAN_FRONTEND=noninteractive

# --- 1. Lo que el SDK necesita (los mismos paquetes que instala su instalador)
need=""
for p in bluez python3 python3-dbus python3-gi python3-cryptography curl ca-certificates kmod; do
    dpkg -s "$p" >/dev/null 2>&1 || need="$need $p"
done
# ca-certificates se pone siempre al día, como hace el instalador del SDK: el
# SDK se niega a conectar mientras el sistema confíe en una raíz comprometida,
# y un Ubuntu recién descargado trae la lista de 2024.
[ -n "$need" ] && echo "instalando:$need"
echo "poniendo al día los certificados del sistema"
# shellcheck disable=SC2086
if ! { apt-get update -qq && apt-get install -y -qq --no-install-recommends $need ca-certificates; }; then
    echo "ERROR: no se pudieron instalar o actualizar los paquetes"
    exit 10
fi

# --- 2. Firmware
# El núcleo de WSL no lee /lib/firmware de la distribución; sí lee /mnt/wsl,
# que es temporal (se pierde al apagar WSL), así que se copia en cada arranque.
BASE=https://git.kernel.org/pub/scm/linux/kernel/git/firmware/linux-firmware.git/plain
FW=/mnt/wsl/muse-fw

fetch() {
    dest=/lib/firmware/$1
    if [ -s "$dest" ]; then
        echo "ya está: $1"
    else
        mkdir -p "$(dirname "$dest")"
        if curl -fsSL -o "$dest.tmp" "$BASE/$1"; then
            mv "$dest.tmp" "$dest"
            echo "descargado: $1 ($(stat -c %s "$dest") bytes)"
        else
            rm -f "$dest.tmp"
            echo "no disponible: $1"
        fi
    fi
    if [ -s "$dest" ]; then
        mkdir -p "$FW/$(dirname "$1")"
        cp "$dest" "$FW/$1"
    fi
}

mkdir -p "$FW"
for f in "$@"; do
    case "$f" in
        */*.bin | */*.sfi | */*.ddc | */*.hcd | */*.tlv | */*.bseq | */*.dfu) fetch "$f" ;;
        *) echo "no es un firmware: $f" ;;
    esac
done
printf '%s' "$FW" > /sys/module/firmware_class/parameters/path

# --- 3. El móvil Android escribe paquetes grandes; BlueZ necesita este MTU (lo hace el instalador oficial).
CONF=/etc/bluetooth/main.conf
if ! grep -q '^ExchangeMTU = 256' "$CONF" 2>/dev/null; then
    if grep -q '^\[GATT\]' "$CONF" 2>/dev/null; then
        sed -i '/^\[GATT\]/a ExchangeMTU = 256' "$CONF"
    else
        printf '\n[GATT]\nExchangeMTU = 256\n' >> "$CONF"
    fi
    echo "ExchangeMTU = 256 añadido"
fi

# --- 4. El controlador. Si pide un firmware que no está, se descarga y se vuelve a cargar.
tries=0
while :; do
    before=$(dmesg | wc -l)
    rmmod btusb 2>/dev/null
    sleep 1
    if ! modprobe btusb; then
        echo "ERROR: este núcleo de WSL no trae el controlador btusb"
        exit 11
    fi
    sleep 6
    tries=$((tries + 1))
    got=0
    for m in $(dmesg | tail -n +$((before + 1)) | sed -n 's/.*Direct firmware load for \([^ ]*\) failed.*/\1/p' | sort -u); do
        [ -s "$FW/$m" ] && continue
        fetch "$m"
        [ -s "$FW/$m" ] && got=1
        # Realtek pide el firmware y, después, su configuración: se trae ya para no recargar otra vez.
        case "$m" in
            rtl_bt/*_fw_v2.bin) fetch "${m%_fw_v2.bin}_fw.bin"; fetch "${m%_fw_v2.bin}_config.bin" ;;
            rtl_bt/*_fw.bin) fetch "${m%_fw.bin}_config.bin" ;;
        esac
    done
    if [ "$got" = 0 ] || [ "$tries" -ge 4 ]; then
        break
    fi
    echo "firmware nuevo: se vuelve a cargar el controlador"
done

if [ ! -e /sys/class/bluetooth/hci0 ]; then
    echo "ERROR: el adaptador no apareció en WSL"
    dmesg | grep -iE 'bluetooth|btusb|firmware|usb [0-9]' | tail -12
    exit 12
fi

# --- 5. El servicio. Otro Linux encendido no debe quedarse con el adaptador (lo explica take_adapter.py).
if [ -d /run/systemd/system ]; then
    systemctl stop bluetooth 2>/dev/null
else
    pkill -x bluetoothd 2>/dev/null
fi
python3 "$(dirname "$0")/take_adapter.py" || echo "no se pudo reservar el adaptador; se sigue"
if [ -d /run/systemd/system ]; then
    systemctl restart bluetooth
else
    mkdir -p /run/dbus
    pgrep -x dbus-daemon >/dev/null || dbus-daemon --system --fork
    pkill -x bluetoothd 2>/dev/null
    sleep 1
    (/usr/libexec/bluetooth/bluetoothd >/dev/null 2>&1 &)
fi
sleep 3
echo "--- núcleo"
dmesg | grep -iE 'hci0' | tail -6
if [ -d /run/systemd/system ]; then
    echo "--- bluetooth: $(systemctl is-active bluetooth)"
fi
seen=1
for _ in 1 2 3 4 5; do
    bluetoothctl show 2>&1 | grep -E 'Controller|Powered|Roles|SupportedInstances' && seen=0 && break
    sleep 2
done
if [ "$seen" != 0 ]; then
    echo "ERROR: el servicio de Bluetooth no ve el adaptador"
    exit 13
fi
exit 0

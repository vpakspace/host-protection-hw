# Домашнее задание «Защита хоста»

**Студент:** Пак Владислав
**Дата:** 21.04.2026

## Стенд

| Компонент | Значение |
|---|---|
| ОС | Oracle VirtualBox VM, Ubuntu 24.04.4 LTS |
| Ядро | Linux 6.17.0-20-generic |
| eCryptfs | `ecryptfs-utils 111-6ubuntu3` |
| LUKS | `cryptsetup 2.7.0-1ubuntu4.2` (LUKS2, cipher `aes-xts-plain64`, keyslot `argon2id`) |
| AppArmor | `apparmor 4.0.1really4.0.1-0ubuntu0.24.04.5` |

> Скриншоты в `img/` — это текстовый вывод терминала, отрендеренный в PNG скриптом [`render_screenshot.py`](render_screenshot.py). Исходные логи для каждого шага лежат в [`logs/`](logs/).

---

## Задание 1. Шифрование домашнего каталога пользователя eCryptfs

### Шаги

```bash
# 1. Установка
sudo apt install -y ecryptfs-utils

# 2. Создание пользователя
sudo adduser --disabled-password --gecos "" cryptouser
echo "cryptouser:CryptPass123" | sudo chpasswd

# 3. Создание тестовых файлов в незашифрованном home
sudo -u cryptouser bash -c \
  'echo "Secret plain text: банковский счёт N:1234-5678" > /home/cryptouser/secret.txt
   echo "Top secret data" > /home/cryptouser/passwords.txt'

# 4. Миграция home-директории в eCryptfs
echo "CryptPass123" | sudo ecryptfs-migrate-home -u cryptouser

# 5. Логин пользователя (PAM монтирует eCryptfs автоматически)
echo "CryptPass123" | su - cryptouser -c "ls -la; cat secret.txt"
```

### 1.1. Исходные данные до шифрования

`ecryptfs-migrate-home` сохраняет оригинальный каталог как `/home/cryptouser.XXXXXXXX` (в моём запуске — `J6H13iKo`). Файлы лежат plain text:

![Исходные данные](img/task1_01_before_encryption.png)

### 1.2. Зашифрованные данные в `/home/.ecryptfs/cryptouser/.Private/`

Имена файлов зашифрованы (`ECRYPTFS_FNEK_ENCRYPTED.*`), размер 12288 байт (заголовок eCryptfs + padding вместо исходных 61 байт), содержимое — бинарный шум:

![Зашифрованные файлы](img/task1_02_encrypted_files.png)

### 1.3. Прозрачная расшифровка при входе пользователя

После `su - cryptouser` PAM-модуль `pam_ecryptfs.so` монтирует `/home/cryptouser` поверх `.Private`, используя пароль для разблокировки wrapped passphrase. Содержимое файлов снова читаемо:

![После логина](img/task1_03_after_login.png)

Активный mount (виден только внутри сессии пользователя):

```
/home/.ecryptfs/cryptouser/.Private on /home/cryptouser type ecryptfs
(rw,nosuid,nodev,relatime,ecryptfs_fnek_sig=9c78e7408cfd0cd1,
 ecryptfs_sig=f0083a7166d3003b,ecryptfs_cipher=aes,ecryptfs_key_bytes=16,
 ecryptfs_unlink_sigs)
```

Параметры: шифр **AES-128**, отдельные ключи для контента (`ecryptfs_sig`) и имён файлов (`ecryptfs_fnek_sig`).

---

## Задание 2. Шифрование раздела LUKS

Вместо выделения физического диска создан **loop-контейнер 100 МБ** — для LUKS это неотличимо от реального раздела.

### 2.1. Создание контейнера 100 МБ и loop-устройства

```bash
dd if=/dev/zero of=/tmp/luks_volume.img bs=1M count=100
sudo losetup -f --show /tmp/luks_volume.img   # → /dev/loop20
```

![Создание контейнера](img/task2_01_setup.png)

### 2.2. Форматирование раздела LUKS2

```bash
echo -n "TestLUKS123" | sudo cryptsetup luksFormat --type luks2 --batch-mode /dev/loop20
sudo cryptsetup luksDump /dev/loop20
```

Заголовок LUKS2 показывает: шифр `aes-xts-plain64`, 512-битный ключ, KDF `argon2id` (Memory 1 GiB, 9 iterations, 4 threads):

![luksDump](img/task2_02_format.png)

### 2.3. Открытие тома, создание ФС и запись данных

```bash
echo -n "TestLUKS123" | sudo cryptsetup open /dev/loop20 secure_vol
sudo mkfs.ext4 -L secure_data /dev/mapper/secure_vol
sudo mount /dev/mapper/secure_vol /mnt/secure_data
echo "Очень секретная информация в LUKS-контейнере" | sudo tee /mnt/secure_data/secret.txt
```

![Mount + запись](img/task2_03_mount_write.png)

### 2.4. Закрытие тома и верификация шифрования

```bash
sudo umount /mnt/secure_data
sudo cryptsetup close secure_vol
sudo xxd -l 16 /dev/loop20                     # LUKS magic
sudo dd if=/dev/loop20 bs=512 skip=40000 | xxd # область данных → случайный шум
```

- Первые 4 байта контейнера — ASCII `LUKS` (`4c 55 4b 53`) + magic `babe 0002` (LUKS v2).
- Область данных после закрытия — неотличимая от случайного шума последовательность байт.
- `strings /dev/loop20 | grep secret` не находит ни одной строки — plaintext действительно зашифрован.

![Верификация](img/task2_04_verify.png)

---

## Задание 3 * (дополнительное). Эксперимент с AppArmor

### 3.1. Установка и статус

AppArmor уже был предустановлен в Ubuntu 24.04. Доустановил утилиты и профили:

```bash
sudo apt install -y apparmor-utils apparmor-profiles
sudo aa-status
```

На старте — 193 загруженных профиля, 96 в enforce mode (в основном snap-confine, evince, cupsd, man):

![aa-status](img/task3_01_status.png)

### 3.2. Тестовая программа и профиль

Сделал простой скрипт `/tmp/read_hosts.sh`, читающий `/etc/hosts`, `/etc/passwd` и `/root/`. Без профиля скрипт под `sudo` спокойно читает всё. Написал AppArmor-профиль, где `/etc/hosts` разрешён, а `/etc/passwd` и `/root/**` явно **запрещены**:

```apparmor
abi <abi/3.0>,
include <tunables/global>

/tmp/read_hosts.sh {
  include <abstractions/base>
  include <abstractions/bash>

  /tmp/read_hosts.sh r,
  /bin/bash ix,
  /usr/bin/bash ix,
  /usr/bin/cat mrix,
  /usr/bin/head mrix,
  /usr/bin/ls mrix,
  /usr/bin/echo mrix,

  /etc/hosts r,

  deny /etc/passwd r,
  deny /root/** r,
  deny /root/ r,
}
```

![Профиль](img/task3_02_profile.png)

### 3.3. Загрузка профиля и проверка в enforce mode

```bash
sudo apparmor_parser -r /etc/apparmor.d/tmp.read_hosts.sh
sudo aa-status | grep read_hosts       # /tmp/read_hosts.sh в enforce mode
sudo /tmp/read_hosts.sh
```

Результат: `/etc/hosts` читается, `/etc/passwd` → **Permission denied**, `/root/` тоже закрыт — несмотря на `sudo` и то, что uid=0:

![Enforce mode](img/task3_03_enforce.png)

Соответствующая запись AppArmor в `dmesg`:

```
apparmor="DENIED" operation="open" class="file"
profile="/tmp/read_hosts.sh" name="/dev/tty"
pid=13627 comm="read_hosts.sh" requested_mask="wr" denied_mask="wr"
```

> При явных `deny`-правилах AppArmor часто работает тихо (без kernel audit), чтобы не забивать логи ожидаемым потоком отказов. В примере `/dev/tty` отказ возник потому, что bash попытался открыть терминал на запись, а в профиле этого пути нет — демонстрация whitelist-модели.

### 3.4. Отключение AppArmor

```bash
# Снимаем профиль с нашего скрипта
sudo aa-disable /tmp/read_hosts.sh
sudo rm -f /etc/apparmor.d/disable/tmp.read_hosts.sh \
           /etc/apparmor.d/tmp.read_hosts.sh

# Останавливаем и отключаем службу
sudo systemctl stop apparmor.service
sudo systemctl disable apparmor.service

# Выгружаем все профили из ядра → 0 in enforce mode
sudo aa-teardown
sudo aa-status
```

![Отключение](img/task3_04_remove.png)

Для полного удаления можно было бы выполнить `sudo apt purge -y apparmor apparmor-utils apparmor-profiles`, но в рабочей VM я остановился на `systemctl disable` + `aa-teardown`, чтобы не задеть зависимые сервисы (cupsd, evince, snapd). После проверки службу вернул обратно в работу.

---

## Структура репозитория

```
host-protection-hw/
├── README.md                 # это руководство
├── render_screenshot.py      # PIL-рендер текстовых логов в PNG
├── img/                      # 11 скриншотов для трёх заданий
│   ├── task1_01_before_encryption.png
│   ├── task1_02_encrypted_files.png
│   ├── task1_03_after_login.png
│   ├── task2_01_setup.png
│   ├── task2_02_format.png
│   ├── task2_03_mount_write.png
│   ├── task2_04_verify.png
│   ├── task3_01_status.png
│   ├── task3_02_profile.png
│   ├── task3_03_enforce.png
│   └── task3_04_remove.png
└── logs/                     # исходные терминальные логи каждого шага
    ├── task1_01_before.txt
    ├── task1_02_encrypted.txt
    ├── task1_03_after_login_raw.txt
    ├── task2_01_setup.txt
    ├── task2_02_format.txt
    ├── task2_03_mount_write.txt
    ├── task2_04_verify.txt
    ├── task3_01_status.txt
    ├── task3_02_profile.txt
    ├── task3_03_enforce.txt
    └── task3_04_remove.txt
```

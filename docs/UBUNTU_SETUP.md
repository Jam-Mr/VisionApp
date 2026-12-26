# Ubuntu Desktop — установка Vision Studio

[README](../README.md) · [Руководство](USER_GUIDE.ru.md) · [English guide](USER_GUIDE.md)

Инструкция рассчитана на Ubuntu Desktop 24.04 LTS, x86-64, Bash и штатный Python 3.12. Проверены [ограничения проекта](../pyproject.toml) (Python 3.10–3.12) и требования к Python в метаданных локальных пакетов Windows, включая PySide6 Essentials 6.11.1. Установка на Ubuntu, наличие пакетов в репозиториях, совместимость Linux-сборок и работа GPU здесь не проверялись.

**Ubuntu 22.04.** Штатный Python 3.10 входит в диапазон проекта, но системная glibc старее. Если pip не находит совместимую сборку PySide6 или Qt требует более новую glibc, используйте 24.04. Не заменяйте системные Python и glibc вручную.

## 1. Системные библиотеки и окружение

Откройте терминал в папке исходников с `pyproject.toml` и `app/`. Используйте свежую копию без чужого каталога `.venv`. Для установки нужны интернет и права администратора для apt. Не запускайте pip и приложение через sudo.

```bash
ls pyproject.toml app/main.py
sudo apt update
sudo apt install -y python3 python3-venv python3-pip \
  libgl1 libegl1 libgl1-mesa-dri libglib2.0-0t64 libdbus-1-3 \
  libfontconfig1 libfreetype6 libx11-xcb1 libxrender1 libxext6 \
  libxcb1 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
  libxcb-randr0 libxcb-render0 libxcb-render-util0 libxcb-shape0 \
  libxcb-shm0 libxcb-sync1 libxcb-xfixes0 libxcb-xkb1 \
  libxkbcommon0 libxkbcommon-x11-0 libsm6 libice6
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -c "import sys; print(sys.executable)"
```

Последняя строка должна указывать на `.venv/bin/python`. На 22.04 замените в команде apt `libglib2.0-0t64` на `libglib2.0-0`. При ошибке apt остановитесь и проверьте доступность пакетов для своего выпуска.

## 2. PyTorch — выберите один вариант

**CPU** подходит для первого запуска и компьютеров без совместимой NVIDIA.

```bash
python -m pip install torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cpu
```

**NVIDIA** — пример с CUDA 11.8 для совместимой карты и драйвера. Сначала выполните `nvidia-smi`. Если карта не видна или драйвер не поддерживает эту сборку, выберите CPU. Индекс cu118 не устанавливает системный драйвер.

```bash
python -m pip install torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu118
```

## 3. Установка, проверка и запуск

После одного из вариантов выполните в том же терминале:

```bash
python -m pip install -e ".[vision,test]"
python -m pip check
python - <<'PY'
import torch, torchvision
print(torch.__version__, torchvision.__version__)
print("CUDA:", torch.version.cuda, "GPU available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print(torch.cuda.get_device_name(0))
PY
python -m app.cli --help
python -m app.main
```

Для CPU ожидается `False`. Для работы на GPU убедитесь, что получены `True` и название карты. Если нет, проверьте, что активировано нужное окружение и установлена сборка cu118. В приложении можно выбрать CPU.

При первом запуске создайте проект в доступной для записи папке. При следующих запусках из корня исходников достаточно:

```bash
source .venv/bin/activate
python -m app.main
```

Файл `.cmd` предназначен для Windows. Чтобы проверить приложение без вывода окон, закройте его и выполните:

```bash
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

Переменная действует только на эту команду. Тесты без экрана не проверяют вывод на рабочий стол.

## 4. Если Qt не загружает xcb

Запускайте из графического сеанса. При пустых DISPLAY и WAYLAND_DISPLAY откройте терминал на рабочем столе Ubuntu. Для диагностики выполните:

```bash
echo "DISPLAY=$DISPLAY WAYLAND_DISPLAY=$WAYLAND_DISPLAY"
plugins=$(python -c 'from PySide6.QtCore import QLibraryInfo as Q; print(Q.path(Q.LibraryPath.PluginsPath))')
ldd "$plugins/platforms/libqxcb.so" | grep 'not found'
QT_DEBUG_PLUGINS=1 QT_QPA_PLATFORM=xcb python -m app.main
```

Пустой вывод grep означает, что ldd не нашёл пропущенных библиотек. Для `libxcb-cursor.so.0` установите `sudo apt install libxcb-cursor0`. Для остальных проверьте список в шаге 1. Если журнал указывает на `cv2/qt/plugins` вместо PySide6, проверьте загрузку плагинов Qt отдельно для одного запуска:

```bash
QT_PLUGIN_PATH="$plugins" QT_QPA_PLATFORM_PLUGIN_PATH="$plugins/platforms" python -m app.main
```

Не копируйте плагины между версиями Qt и не задавайте эти переменные глобально.

## 5. Поиск по классам проекта (необязательно)

Поместите файлы `yoloe-26m-seg.pt` и `mobileclip2_b.ts` в `AutoAnnotationModels/` в корне проекта приложения. [Официальные ссылки и SHA-256](../README.md#optional-project-class-search). Проверьте обе суммы и установите токенизатор в активное окружение:

```bash
sha256sum AutoAnnotationModels/yoloe-26m-seg.pt AutoAnnotationModels/mobileclip2_b.ts
python -m pip install https://github.com/ultralytics/CLIP/archive/294e85f96fe82420faaf7bc07773efe869157ac2.zip
python -m pip check
```

Модель с суффиксом `-pf` не заменяет текстовую. Добавьте классы, откройте **Разметка → Авторазметка → Искать только классы проекта**, задайте разные описания на английском и проверьте предложения на одном изображении.

## 6. ROS2 (необязательно)

Для обычного просмотра пропустите этот шаг. Пример предполагает уже установленную ROS2 Jazzy на 24.04 и настроенный репозиторий ROS. На 22.04 используйте Humble вместо Jazzy. Начните в новом терминале в корне исходников.

```bash
source /opt/ros/jazzy/setup.bash
sudo apt install ros-$ROS_DISTRO-vision-msgs ros-$ROS_DISTRO-cv-bridge ros-$ROS_DISTRO-rqt-image-view
export ROS_DOMAIN_ID=0
export VISION_ROS_PYTHON=/usr/bin/python3
/usr/bin/python3 -c "import rclpy, cv_bridge, vision_msgs"
source .venv/bin/activate
python -m app.main
```

Мост использует системный Python отдельно от приложения. Не устанавливайте ROS в .venv. Для проверки публикации загрузите то же окружение ROS и задайте тот же ROS_DOMAIN_ID в другом терминале. См. [проверку топиков](USER_GUIDE.md#optional-ros2-output).

## 7. Безопасное обновление

Остановите задачи, закройте приложение и сохраните копию всей папки пользовательского проекта. Оставьте рабочие исходники и окружение на месте. Подготовьте новую версию в отдельной папке, повторите установку по её файлу pyproject.toml и запустите тесты. Для первого запуска новой версии используйте отдельные настройки, чтобы не открыть последний рабочий проект:

```bash
VISION_STUDIO_SETTINGS_INI="$(mktemp -d)/settings.ini" python -m app.main
```

Проверьте копию проекта. Для возврата запускайте прежнюю версию с прежним окружением и исходной копией данных.

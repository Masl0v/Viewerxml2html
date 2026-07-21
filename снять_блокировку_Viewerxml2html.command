#!/bin/bash
APP="/Applications/Viewerxml2html.app"

if [ ! -d "$APP" ]; then
  echo "Не найдено приложение $APP"
  echo "Сначала скопируйте \"Viewerxml2html.app\" в папку Программы (/Applications), затем запустите этот файл снова."
  read -p "Нажмите Enter, чтобы закрыть это окно..."
  exit 1
fi

xattr -dr com.apple.quarantine "$APP"

echo "Готово! Блокировка снята."
echo "Теперь Viewerxml2html можно открывать обычным двойным кликом и через «Открыть с помощью»."
read -p "Нажмите Enter, чтобы закрыть это окно..."

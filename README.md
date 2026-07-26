# loading...

**loading...** — личный Telegram-бот для загрузки видео по ссылке.

Отправляешь ссылку, выбираешь качество и получаешь готовый видеофайл прямо в Telegram.

Проект рассчитан на личное использование небольшим количеством доверенных аккаунтов.

## Возможности

- загрузка видео с YouTube;
- загрузка видео с VK Видео;
- загрузка видео с Rutube;
- загрузка видео с TikTok;
- получение названия, длительности и обложки видео;
- выбор качества перед скачиванием;
- отображение примерного размера файла;
- красивый прогресс загрузки;
- отображение скорости и оставшегося времени;
- отмена загрузки в процессе;
- объединение видео и аудио через FFmpeg;
- отправка файлов прямо в Telegram;
- поддержка файлов размером примерно до 1,9 ГБ;
- автоматическое удаление временных файлов;
- история последних 10 успешных загрузок;
- доступ только для разрешённых Telegram-аккаунтов;
- одновременная обработка до двух загрузок;
- меню команд Telegram.

## Как работает бот

```text
Ссылка на видео
        ↓
Получение информации через yt-dlp
        ↓
Обложка, название и варианты качества
        ↓
Выбор качества
        ↓
Скачивание видео
        ↓
Объединение видео и звука через FFmpeg
        ↓
Отправка файла в Telegram
        ↓
Удаление временных файлов
Команды
Команда	Описание
/start	Главное сообщение бота
/help	Инструкция и список возможностей
/history	Последние 10 успешных загрузок
/id	Показать свой Telegram ID

После регистрации команд можно начать вводить, например, /his, и Telegram предложит /history.

Требования

Для запуска нужны:

macOS или Linux;
Python 3.13;
Git;
uv;
FFmpeg;
локальный Telegram Bot API Server;
Telegram-бот, созданный через BotFather;
api_id и api_hash с сайта Telegram.
Структура проекта
loading-bot/
├── data/
│   └── .gitkeep
├── downloads/
│   └── .gitkeep
├── src/
│   └── loading/
│       ├── __init__.py
│       ├── config.py
│       ├── formatting.py
│       ├── main.py
│       ├── progress.py
│       ├── keyboards/
│       │   ├── __init__.py
│       │   └── formats.py
│       └── services/
│           ├── __init__.py
│           ├── downloader.py
│           ├── history.py
│           └── video_info.py
├── .env.example
├── .gitignore
├── .python-version
├── pyproject.toml
├── README.md
└── uv.lock
Установка
1. Клонировать репозиторий
git clone https://github.com/ТВОЙ_USERNAME/loading-bot.git
cd loading-bot
2. Установить uv

На macOS:

brew install uv

Проверка:

uv --version
3. Установить Python
uv python install 3.13
uv python pin 3.13

Проверка:

uv run python --version
4. Установить FFmpeg

На macOS:

brew install ffmpeg

Проверка:

ffmpeg -version
5. Создать Telegram-бота

Открой в Telegram:

@BotFather

Создай бота командой:

/newbot

После создания BotFather выдаст токен:

1234567890:ABCDEFGHIJKLMNOPQRSTUVWXYZ

Токен является секретным. Не публикуй его и не добавляй в GitHub.

6. Узнать Telegram ID

После первого запуска отправь боту:

/id

Бот покажет ID аккаунта.

Для двух пользователей ID записываются через запятую.

7. Настроить .env

Создай файл:

cp .env.example .env

Пример содержимого:

BOT_TOKEN=токен_бота
ALLOWED_USERS=123456789,987654321

TELEGRAM_API_ID=12345678
TELEGRAM_API_HASH=твой_api_hash

Где:

BOT_TOKEN — токен от BotFather;
ALLOWED_USERS — разрешённые Telegram ID;
TELEGRAM_API_ID — api_id Telegram-приложения;
TELEGRAM_API_HASH — api_hash Telegram-приложения.

api_id и api_hash можно получить на:

https://my.telegram.org

Открой раздел:

API development tools
Локальный Telegram Bot API

Обычный облачный Bot API имеет ограничения на отправку больших файлов.

Проект использует локальный Telegram Bot API Server, чтобы отправлять видео размером примерно до 2 ГБ.

Сборка сервера на macOS

Установи зависимости:

brew install cmake gperf openssl

Клонируй официальный сервер:

cd ~/Desktop
git clone --recursive https://github.com/tdlib/telegram-bot-api.git
cd telegram-bot-api
mkdir build
cd build

Собери проект:

cmake \
  -DCMAKE_BUILD_TYPE=Release \
  -DOPENSSL_ROOT_DIR=$(brew --prefix openssl) \
  ..
cmake --build . --target telegram-bot-api -j4

Проверь наличие файла:

find . -name telegram-bot-api -type f

Ожидаемый результат:

./telegram-bot-api
Первый переход на локальный API

Перед первым использованием локального API выполни один раз:

curl "https://api.telegram.org/botТВОЙ_BOT_TOKEN/logOut"

Не публикуй токен.

Запуск локального API
cd ~/Desktop/telegram-bot-api/build
./telegram-bot-api \
  --api-id=ТВОЙ_API_ID \
  --api-hash=ТВОЙ_API_HASH \
  --local \
  --http-port=8081

После запуска терминал будет выглядеть так, будто он завис. Это нормально: сервер работает и ждёт запросов.

Оставь этот терминал открытым.

Проверить порт можно в другой вкладке:

lsof -i :8081
Запуск бота

Для работы нужны два открытых терминала.

Терминал 1 — локальный Telegram Bot API
cd ~/Desktop/telegram-bot-api/build
./telegram-bot-api \
  --api-id=ТВОЙ_API_ID \
  --api-hash=ТВОЙ_API_HASH \
  --local \
  --http-port=8081
Терминал 2 — Telegram-бот

Перейди в папку проекта:

cd ~/Desktop/loading-bot

Для чистого запуска пересоздай виртуальное окружение:

rm -rf .venv
uv sync
uv run loading-bot

Ожидаемый вывод:

loading... запущен
Локальный Telegram Bot API: http://127.0.0.1:8081
Одновременных загрузок: 2
Для остановки нажми Control+C

После этого бот доступен в Telegram.

Обычный повторный запуск

Удалять .venv каждый раз необязательно.

Обычно достаточно:

cd ~/Desktop/loading-bot
uv run loading-bot

Команды:

rm -rf .venv
uv sync
uv run loading-bot

нужны, когда:

окружение сломалось;
изменились зависимости;
появились проблемы с импортами;
проект запускается на новом компьютере.
Использование
Открой бота в Telegram.
Отправь ссылку на поддерживаемое видео.
Дождись карточки с обложкой.
Выбери качество.
Следи за прогрессом.
При необходимости нажми «Отменить загрузку».
После завершения файл появится прямо в Telegram.
История

Команда:

/history

показывает последние 10 успешно загруженных видео.

История хранит:

название;
исходную ссылку;
выбранное качество;
размер;
дату загрузки.

В интерфейсе отображаются кликабельные названия видео.

История хранится локально:

data/history.json

Этот файл не должен попадать в GitHub.

Временные файлы

Во время работы файлы сохраняются в:

downloads/<telegram_id>/<job_id>/

После успешной отправки, ошибки или отмены временные файлы удаляются автоматически.

Проверить папку можно командой:

find downloads -type f

После завершения загрузок команда не должна показывать видеофайлы.

Ограничения
Максимальный размер одного итогового файла — около 1,9 ГБ.
Для загрузки больших файлов требуется достаточно свободного места на диске.
Во время объединения могут одновременно существовать видео, аудио и готовый MP4.
Скорость зависит от источника видео, скорости скачивания и скорости отдачи интернета.
На мобильном интернете отправка большого файла в Telegram может занимать продолжительное время.
Некоторые закрытые, приватные или возрастные видео могут требовать авторизацию.
TikTok и другие сервисы периодически меняют внутренние механизмы, поэтому иногда требуется обновить yt-dlp.
Обновление зависимостей

Обновить зависимости проекта:

uv lock --upgrade
uv sync

Обновить только yt-dlp:

uv add --upgrade yt-dlp

Посмотреть установленную версию:

uv run yt-dlp --version
Безопасность

Никогда не добавляй в GitHub:

.env
BOT_TOKEN
TELEGRAM_API_HASH
TELEGRAM_API_ID
data/history.json
downloads/

Проверь .gitignore:

.env
.venv/
__pycache__/
*.pyc
.DS_Store

downloads/*
!downloads/.gitkeep

data/history.json

Перед каждым push проверяй:

git status

Если .env случайно попал под отслеживание:

git rm --cached .env

После этого смени токен через BotFather.

Разработка

Запуск:

uv run loading-bot

Проверка синтаксиса:

uv run python -m compileall src

Просмотр структуры:

find src -maxdepth 4 -type f | sort

Сохранение изменений:

git add .
git commit -m "описание изменений"
git push
Возможные проблемы
ModuleNotFoundError: No module named 'loading'

Пересоздай окружение:

rm -rf .venv
uv sync
uv run loading-bot
Бот не отвечает

Проверь, запущен ли локальный API:

lsof -i :8081

Проверь бота:

curl "http://127.0.0.1:8081/botТВОЙ_BOT_TOKEN/getMe"
FFmpeg не найден
brew install ffmpeg
TikTok или YouTube перестал скачиваться

Обнови yt-dlp:

uv lock --upgrade-package yt-dlp
uv sync
Файл больше допустимого размера

Отправь ссылку заново и выбери качество ниже.

Загрузка была прервана

Следующая загрузка создаст новую отдельную папку. Остатки отменённой загрузки должны удалиться автоматически.

Правовая информация

Проект предназначен для загрузки материалов, которые пользователь имеет право сохранять.

Соблюдай:

авторские права;
условия использования видеосервисов;
требования законодательства своей страны;
права авторов и владельцев контента.

Автор проекта не несёт ответственности за использование инструмента для незаконного распространения материалов.

Лицензия

Можно использовать лицензию MIT.

Создай файл LICENSE и добавь стандартный текст MIT License.

Статус проекта

Проект находится в активной разработке, но основная функциональность уже работает:

ссылка → качество → скачивание → Telegram

Также обнови `.env.example`:

```env
BOT_TOKEN=

ALLOWED_USERS=

TELEGRAM_API_ID=
TELEGRAM_API_HASH=

После этого:

git add README.md .env.example
git commit -m "docs: add complete setup and usage guide"
git push
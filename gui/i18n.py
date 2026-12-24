# The library tab's languages: tr() takes the English text and gives it in the system's language when it is Russian (NX2A_LANG=en|ru overrides). The other tabs are English only.
import os

from PySide6.QtCore import QLocale

RU = {
    'Library': 'Библиотека', 'Port': 'Вручную', 'Games': 'Список', 'Saves': 'Сохранения', 'Setup': 'Инструменты',
    # first-run settings
    'Your console and games': 'Ваша приставка и игры', 'Settings': 'Настройки',
    'prod.keys of your console': 'prod.keys вашей приставки', 'Firmware (.nca)': 'Прошивка (.nca)', 'Game folders': 'Папки с играми',
    'optional: only some games read it': 'необязательно: нужна только некоторым играм', 'Add…': 'Добавить…', 'Remove': 'Убрать', 'Browse…': 'Обзор…',
    '{n} firmware files found.': 'Найдено файлов прошивки: {n}.', 'No firmware files (.nca) here.': 'Файлов прошивки (.nca) здесь нет.',
    'This is not a folder or a ZIP archive that can be opened.': 'Это не папка и не ZIP-архив, который можно открыть.',
    'Keys, firmware and games stay on this computer.': 'Ключи, прошивка и игры остаются на этом компьютере.',
    'Still missing: {what}.': 'Ещё не хватает: {what}.', 'Download tools': 'Скачать инструменты',
    'Descriptions and pictures': 'Описания и картинки',
    "Optional: one service is enough, and two fill each other's gaps. Only the games' names and these logins are sent.": 'Необязательно: хватит одного сервиса, а два дополняют друг друга. Отправляются только названия игр и эти логины.',
    'Free, texts in English. Log in at {link} with a Twitch account that has two-factor authentication on, register an application (redirect URL http://localhost, client type Confidential) and click New Secret.':
        'Бесплатно, описания на английском. Войдите на {link} с аккаунтом Twitch, где включена двухфакторная защита, зарегистрируйте приложение (Redirect URL: http://localhost, Client Type: Confidential) и нажмите New Secret.',
    'Texts in several languages. It answers an app only with a developer ID, which you ask for on its forum: {link}. Your own login only raises the daily limit.':
        'Описания на нескольких языках. Приложению нужен ID разработчика, его запрашивают на форуме: {link}. Ваш логин только увеличивает дневной лимит.',
    'Client ID': 'Client ID', 'Client Secret': 'Client Secret',
    'Developer ID': 'ID разработчика', 'Developer password': 'Пароль разработчика', 'Your login': 'Ваш логин', 'Your password': 'Ваш пароль',
    # the bar
    'All games': 'Все игры', 'Ready to build': 'Можно собирать', 'Not tried or failed': 'Не проверены', 'Will not run': 'Не пойдут', 'Cover size': 'Размер обложек',
    'Build for:': 'Собирать для:', 'The connected device': 'Подключённое устройство', 'Refresh': 'Обновить', 'Search': 'Поиск',
    'reading the game folders…': 'читаю папки с играми…', '{n} games': 'Игр: {n}', 'Add a folder with your games in Settings.': 'Добавьте папку с играми в настройках.',
    'No games found in these folders.': 'В этих папках игр не нашлось.', 'not a folder: {path}': 'нет такой папки: {path}',
    'no title ID in {n} files (are the keys set?): {names}': 'файлы без title ID, {n} шт. (заданы ли ключи?): {names}',
    # the games
    'Genre': 'Жанр', 'Developer': 'Разработчик', 'Publisher': 'Издатель', 'Released': 'Год', 'Players': 'Игроки', 'Rating': 'Оценка', 'Show all': 'Показать всё',
    'Description and picture: {who}': 'Описание и картинка: {who}',
    'Contents': 'Состав', 'Size': 'Размер', 'update': 'обновление', '{n} updates': 'обновлений: {n}', '{n} DLC': 'DLC: {n}', 'base game': 'игра',
    'playable': 'играбельна', 'partly works': 'частично', 'works for you': 'работает у вас', 'can be tried': 'можно попробовать', 'last try failed': 'не вышло', 'will not run': 'не пойдёт',
    'Tested by nx2android: {what}': 'Проверена в nx2android: {what}',
    'Plays, with parts missing.': 'Работает, но не полностью.', 'You marked it as working. Its profile is kept.': 'Вы отметили её как рабочую. Профиль сохранён.',
    'Not in the nx2android list yet. A try guesses its settings from the game files; it may not start.': 'В списке nx2android её пока нет. При попытке настройки подбираются по файлам игры; она может не запуститься.',
    'The last try failed. You can try again or save a report.': 'Последняя попытка не удалась. Можно попробовать ещё раз или сохранить отчёт.',
    'No setting gets past this limit.': 'Это ограничение настройками не обойти.',
    'This is a 32-bit game, and nx2kami runs 64-bit ones only.': 'Это 32-битная игра, а nx2kami запускает только 64-битные.',
    'The game draws with Vulkan, which nx2kami does not support.': 'Игра рисует через Vulkan, nx2kami это не поддерживает.',
    'There is no base game here, only updates or DLC.': 'Здесь нет самой игры, только обновления или DLC.', 'Reason: {why}': 'Причина: {why}', 'Note: {what}': 'Примечание: {what}',
    # the details
    'Driver': 'Драйвер', 'Game language': 'Язык игры', 'Mode': 'Режим', 'Translations and mods': 'Переводы и моды',
    'Automatic: {name}': 'Автоматически: {name}', "the device's own driver": 'драйвер устройства',
    'Your choice for {gpu}: the newest release, looked up at each build.': 'Ваш выбор для {gpu}: последний релиз, проверяется при каждой сборке.', "The game's profile asks for it.": 'Его требует профиль игры.',
    'No better driver is known for {gpu}.': 'Для {gpu} лучший драйвер неизвестен.',
    'nx2android tested this game on {gpu} with: {what}. Try that one if the picture is wrong.': 'В nx2android эту игру проверяли на {gpu} с драйвером: {what}. Если картинка с ошибками, попробуйте его.',
    'The game was tested with Turnip, which runs on Adreno only: it may draw wrongly here.': 'Игру проверяли с Turnip, а он работает только на Adreno: здесь возможны ошибки картинки.',
    'nx2android tested this game in handheld mode. Choose that one if it is slow or the picture is wrong.':
        'В nx2android эту игру проверяли в портативном режиме. Выберите его, если она тормозит или картинка неправильная.',
    'The base game does not have this language. Unless an update adds it, the game is built in English or its first language.':
        'В самой игре этого языка нет. Если его не добавляет обновление, игра соберётся на английском или на первом из её языков.',
    'Docked (1080p)': 'Док-режим (1080p)', 'Handheld (720p, faster)': 'Портативный (720p, быстрее)',
    'None found in the game\'s folder.': 'В папке игры не найдены.', 'Put the game in a folder of its own to use mods.': 'Чтобы подключать моды, положите игру в отдельную папку.',
    "replaces the game's executable: not supported": 'заменяет исполняемый файл игры: не поддерживается', 'unpack this archive into the game\'s folder first': 'сначала распакуйте архив в папку игры',
    'cannot be read: {why}': 'не читается: {why}', 'translation': 'перевод',
    'Install and start on the device': 'Установить и запустить на устройстве', 'Replace an app signed with another key': 'Заменить приложение с другой подписью', 'Deletes its saves.': 'Его сохранения удалятся.',
    'Build': 'Собрать', 'Try': 'Попробовать', 'Stop the build': 'Остановить', 'Open folder': 'Открыть папку', 'Save report…': 'Сохранить отчёт…',
    'How does it run?': 'Как она работает?', 'Works': 'Работает', 'Has problems': 'С проблемами', 'Does not start': 'Не запускается',
    'Folder for the report': 'Папка для отчёта', 'Report saved: {file}. It holds logs and the profile, no keys or game files.': 'Отчёт сохранён: {file}. В нём журналы и профиль, без ключей и файлов игры.',
    # the build
    'starting…': 'запуск…', '{time} left': 'осталось {time}', 'done in {time}': 'готово за {time}', 'cancelled': 'отменено', 'failed after {time}: {why}': 'не вышло через {time}: {why}', 'the log says why': 'причина в журнале',
    'Set prod.keys first.': 'Сначала укажите prod.keys.', 'Log': 'Журнал',
}

GENRES = {   # IGDB's, which come in English only
    'Point-and-click': 'Point-and-click', 'Fighting': 'Файтинг', 'Shooter': 'Шутер', 'Music': 'Музыкальная', 'Platform': 'Платформер', 'Puzzle': 'Головоломка', 'Racing': 'Гонки',
    'Real Time Strategy (RTS)': 'Стратегия в реальном времени', 'Role-playing (RPG)': 'Ролевая', 'Simulator': 'Симулятор', 'Sport': 'Спорт', 'Strategy': 'Стратегия',
    'Turn-based strategy (TBS)': 'Пошаговая стратегия', 'Tactical': 'Тактика', "Hack and slash/Beat 'em up": 'Слэшер', 'Quiz/Trivia': 'Викторина', 'Pinball': 'Пинбол', 'Adventure': 'Приключение',
    'Indie': 'Инди', 'Arcade': 'Аркада', 'Visual Novel': 'Визуальная новелла', 'Card & Board Game': 'Карточная или настольная', 'MOBA': 'MOBA',
}


def genre(name): return GENRES.get(name, name) if language() == 'ru' else name


def language():
    want = os.environ.get('NX2A_LANG', '')
    return want if want in ('en', 'ru') else 'ru' if QLocale.system().name().startswith('ru') else 'en'


def tr(text, **kw):
    s = RU.get(text, text) if language() == 'ru' else text
    return s.format(**kw) if kw else s

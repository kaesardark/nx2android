# The app's languages: tr() takes the English text and gives it in the system's language when it is Russian (NX2A_LANG=en|ru overrides). localize() does it for the texts a finished
# tab holds, so that app.py's stay as nx2android writes them; what a tab writes later goes through tr(). porter's own messages in the log are English.
import os, re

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
    'Install on the device': 'Установить на устройство', 'Replace an app signed with another key': 'Заменить приложение с другой подписью', 'Deletes its saves.': 'Его сохранения удалятся.',
    'Build': 'Собрать', 'Try': 'Попробовать', 'Stop the build': 'Остановить', 'Open folder': 'Открыть папку', 'Save report…': 'Сохранить отчёт…',
    'How does it run?': 'Как она работает?', 'Works': 'Работает', 'Has problems': 'С проблемами', 'Does not start': 'Не запускается',
    'Folder for the report': 'Папка для отчёта', 'Report saved: {file}. It holds logs and the profile, no keys or game files.': 'Отчёт сохранён: {file}. В нём журналы и профиль, без ключей и файлов игры.',
    # the build
    'The whole build': 'Вся сборка', '{time} so far': 'прошло {time}', 'about {n} min left': 'осталось примерно {n} мин', 'about a minute left': 'осталось около минуты',
    '{stage}: done in {time}': '{stage}: готово за {time}', '{stage}: failed after {time}': '{stage}: не вышло через {time}',
    'Your prod.keys is too old for this game: it needs {need}, and the newest key there is {have}. Update your Switch, dump prod.keys from it again and choose the new file in Settings.':
        'Ваш prod.keys слишком старый для этой игры: ей нужен {need}, а самый новый ключ в файле – {have}. Обновите приставку, снимите с неё prod.keys заново и выберите новый файл в «Настройках».',
    'starting…': 'запуск…', '{time} left in this step': 'до конца этапа {time}', '{done} of {total}': '{done} из {total}', 'done in {time}': 'готово за {time}', 'done in {time}, the game is on the device': 'готово за {time}, игра установлена на устройство', 'cancelled': 'отменено', 'failed after {time}: {why}': 'не вышло через {time}: {why}', 'the log says why': 'причина в журнале',
    'Set prod.keys first.': 'Сначала укажите prod.keys.', 'Log': 'Журнал',
    # the stages of a build and their steps (NUMBERED: without the numbers in them)
    'copy the game to this computer': 'Копирование игры на компьютер', 'decompress NSZ / XCZ': 'Распаковка NSZ / XCZ', 'build nx_extract': 'Подготовка распаковщика', 'extract DLC': 'Распаковка DLC',
    'extract system data': 'Распаковка системных данных', 'extract': 'Распаковка игры', 'rewrite': 'Переработка кода игры', 'mods': 'Моды', '60 fps': '60 кадров в секунду', 'shader split': 'Поиск шейдеров',
    'GLSLC capture': 'Сбор шейдеров игры', 'shader capture': 'Сбор шейдеров игры', 'UE legacy decode': 'Распаковка файлов Unreal Engine', 'UE shader decode': 'Распаковка шейдеров Unreal Engine',
    'TT archive shaders': 'Распаковка архивов с шейдерами', 'Vulkan shaders': 'Шейдеры', 'host': 'Сборка движка', 'APK': 'Сборка APK', 'data pack': 'Упаковка данных игры', 'heap check': 'Проверка памяти',
    'install': 'Установка на устройство', 'checking the inputs': 'проверка файлов', 'building the translator': 'подготовка переводчика', 'translating shaders': 'перевод',
    'translating shaders again': 'повторный перевод части', 'translating shaders again (1D fetch slots)': 'повторный перевод части', 'optimizing vertex shaders': 'оптимизация вершинных',
    'translating geometry shaders': 'перевод геометрических', 'checking shaders': 'проверка', 'finishing shaders': 'завершение', 'compressing shaders': 'сжатие', 'compressing the RomFS': 'сжатие файлов игры', 'downloading': 'скачивание',
    'finding the device': 'поиск устройства', 'unpacking': 'распаковка',
    # the game languages
    'English (default)': 'Английский (по умолчанию)', 'Japanese': 'Японский', 'French': 'Французский', 'German': 'Немецкий', 'Italian': 'Итальянский', 'Spanish': 'Испанский', 'Dutch': 'Нидерландский',
    'Portuguese': 'Португальский', 'Russian': 'Русский', 'Korean': 'Корейский', 'Chinese (Simplified)': 'Китайский (упрощённый)', 'Chinese (Traditional)': 'Китайский (традиционный)',
    'Follow Android system language': 'Как в системе Android',
    # the Port tab
    'Game': 'Игра', 'Options': 'Параметры', 'File…': 'Файл…', 'Folder…': 'Папка…', 'Cancel': 'Отмена', 'none': 'нет', 'Auto': 'Авто', ' GB': ' ГБ',
    "the game's folder, or one dump file (a merged NSP / XCI carries the base game, update and DLC)": 'папка игры или один файл дампа (в объединённом NSP / XCI лежат игра, обновление и DLC)',
    'Choose a game folder.': 'Выберите папку игры.', "the game's name": 'название игры', 'the game folder': 'папка игры', 'Install on the device when done': 'Установить на устройство после сборки',
    'Replace an app of the same package signed with another key (uninstalls it first: its saves are deleted)': 'Заменить приложение с тем же пакетом, но другой подписью (сначала оно удаляется вместе с сохранениями)',
    "as the device has it (an earlier install's folder, else the app's files folder)": 'как сейчас на устройстве (папка прошлой установки или папка приложения)',
    "Push the game's RomFS into that folder (an empty folder, or one of this game: files are added, never deleted)": 'Записать RomFS игры в эту папку (пустую или с этой же игрой: файлы добавляются, но не удаляются)',
    'Game data on the SD card (the app itself stays in internal storage; the bulky RomFS is stored on the SD card)': 'Данные игры на SD-карте (само приложение остаётся во внутренней памяти, на карту идёт большой RomFS)',
    '<b>Slow</b> to install and uninstall': '<b>Медленная</b> установка и удаление',
    'Installing writes many GB to the SD card and uninstalling deletes them again; internal storage is much faster.': 'При установке на карту пишутся многие гигабайты, при удалении они стираются. Внутренняя память намного быстрее.',
    "the profile's package": 'пакет из профиля',
    "60 fps (the profile's own frame-rate cap, else the community's FPSLocker-Warehouse config of the game's build, fetched from GitHub)": '60 кадров в секунду (настройка из профиля, а если её нет, то из базы FPSLocker-Warehouse на GitHub)',
    "Touch game: start with the on-screen gamepad hidden, so every touch but the menu button's goes to the game (the pause menu shows it again)": 'Сенсорная игра: запускать без экранного геймпада, чтобы касания шли в игру (вернуть его можно в меню паузы)',
    "No menu button: hide the on-screen menu button; the Back gesture or key, or a controller's Home/Menu key, opens the menu (port again to show it)": 'Без кнопки меню на экране: меню открывают жест или кнопка «Назад» и Home/Menu на геймпаде (вернуть кнопку можно новой сборкой)',
    "the device's own": 'драйвер устройства', "the device's Roboto": 'Roboto с устройства', "the game's own": 'как в игре',
    "Multithread replay: record the game's Vulkan commands on a thread of their own (faster in busy scenes; port again to turn it off)": 'Команды Vulkan в отдельном потоке (быстрее в сложных сценах; выключить можно новой сборкой)',
    'Development build (debuggable, debug information, DM_CTL key presses)': 'Сборка для разработчика (отладка, отладочные данные, нажатия через DM_CTL)',
    'Experimental: try a game that is not ported to Android yet (it may not start)': 'Эксперимент: попробовать игру, которой ещё нет в списке (может не запуститься)',
    'App name': 'Имя приложения', 'Output folder': 'Куда сохранить', 'Device': 'Устройство', 'RomFS on the device': 'RomFS на устройстве', 'Package': 'Пакет', 'versionCode offset': 'Сдвиг versionCode',
    'Extra address space': 'Доп. адреса памяти', 'Vulkan driver': 'Драйвер Vulkan', 'System font': 'Системный шрифт', 'Mods': 'Моды', 'Picture aspect': 'Формат картинки',
    'Open output folder': 'Открыть папку', 'Install on device': 'Установить на устройство', 'Stage': 'Этап', 'Result': 'Результат', 'Time': 'Время', 'no device connected': 'устройство не подключено',
    'Reading the game folder…': 'Читаю папку игры…', 'Not a folder or dump file: {path}': 'Это не папка и не файл дампа: {path}',
    'No game found in this folder (an NSP, XCI, NSZ or XCZ with a title ID).': 'В этой папке нет игры (нужен NSP, XCI, NSZ или XCZ с title ID).',
    'In the folder: {what}': 'В папке: {what}', 'base game': 'игра', 'update {version}': 'обновление {version}', 'packs {what}': 'соберётся {what}', 'Tested: {what}': 'Проверена: {what}',
    'NSZ / XCZ ({n}): decompressed during the port into a temporary folder, deleted once extracted': 'NSZ / XCZ ({n}): при сборке распакуются во временную папку, потом удалятся',
    'Set the path of your prod.keys on the Setup tab first.': 'Сначала укажите путь к prod.keys на вкладке «Инструменты».', 'failed after {time} (the log says why)': 'не вышло через {time} (причина в журнале)',
    'Game folder': 'Папка игры', 'Mod': 'Мод', 'Mod folder': 'Папка мода',
    # its hints
    "A folder on the device that already holds this game version's RomFS (a dump an emulator reads, e.g. /sdcard/<dump>/romfs),\nwhich the app then reads instead of a copy in its own files folder (7 to 18 GB less). The installer checks the folder and gives the app All files access.\nEmpty: as the device has it (an SD install's card folder too). \"app\": the RomFS back in the app's files folder (from the SD card too). Install only: the port itself does not change.":
        'Папка на устройстве, где уже лежит RomFS этой версии игры (например, дамп для эмулятора, /sdcard/<дамп>/romfs).\nПриложение будет читать её вместо своей копии и займёт на 7–18 ГБ меньше. При установке папка проверяется, а приложение получает доступ ко всем файлам.\nПусто: как сейчас на устройстве (и на SD-карте). «app»: вернуть RomFS в папку приложения (и с SD-карты). Влияет только на установку, не на сборку.',
    "Install under another package than the profile's (org.nx2a.<game>.test), beside your other build of the game.\nAn app of another package has its own saves.":
        'Установить под другим именем пакета (org.nx2a.<игра>.test) рядом с вашей другой сборкой этой игры.\nУ приложения с другим пакетом свои сохранения.',
    "A Vulkan driver library (.so) to pack in the APK and use instead of the device's own,\nsuch as Mesa's Turnip for Adreno GPUs. Empty: the device's driver.\nIf the library does not load on the device, the app uses the device's driver.":
        'Библиотека драйвера Vulkan (.so), которая войдёт в APK вместо драйвера устройства,\nнапример Turnip для Adreno. Пусто: драйвер устройства.\nЕсли библиотека не загрузится, приложение возьмёт драйвер устройства.',
    'A TrueType font (.ttf) to pack as the system font the game asks for.\nOne with CJK characters shows the Chinese and Korean text of a game that draws it with the system font.':
        'Шрифт TrueType (.ttf), который игра получит как системный.\nСо шрифтом, где есть иероглифы, видны китайский и корейский тексты игр, которые рисуют их системным шрифтом.',
    "Your own mods to build in, separated by \"|\": a folder or .zip as emulators read them\n(exefs/<build ID>.ips or .pchtxt code patches, a romfs folder; Atmosphère's atmosphere/ layout too) or one .ips / .pchtxt file.\nCode patches need a port again to change; a file two mods change comes from the first.\nA .zip that holds several mods: add \"::<folder>\" after it to pick one.":
        'Ваши моды через «|»: папка или .zip, как для эмулятора\n(патчи кода exefs/<build ID>.ips или .pchtxt, папка romfs, структура atmosphere/ от Atmosphère), либо один файл .ips / .pchtxt.\nЧтобы сменить патчи кода, нужна новая сборка. Если два мода меняют один файл, берётся первый.\nЕсли в .zip несколько модов, допишите после него «::<папка>».',
    "The picture's aspect for a mod that makes the game draw a wider scene into its 16:9 frame (an ultrawide mod: 21:9).\nThe pause menu's Display Fit and Fill keep it; Stretch fills the screen. Type W:H for another.":
        'Формат картинки для мода, который рисует более широкую сцену в кадре 16:9 (ультраширокий мод: 21:9).\nРежимы Fit и Fill в меню паузы его сохраняют, Stretch растягивает на весь экран. Другой формат введите как Ш:В.',
    "Added to the APK's versionCode. Android does not install an APK over one with a higher versionCode;\nraise this to install a rebuild of the same game version over an earlier rebuild that had an offset, and keep its saves.":
        'Прибавляется к versionCode в APK. Android не ставит APK поверх другого с большим versionCode.\nУвеличьте число, чтобы поставить новую сборку той же версии поверх старой со сдвигом и не потерять сохранения.',
    "Extra address space (the alias region) for a game that takes its memory as address regions.\nOnly for a game that crashes and whose log shows \"AllocateAddressRegion refused (0x1803)\".\nAuto: 8 GB for a game version the profile was not tested with, none for a tested one.\nRaise it (16, 24 …) if the game still runs out. It uses no memory and does not change the speed.":
        'Дополнительное адресное пространство для игр, которые берут память областями адресов.\nНужно, только если игра падает, а в её журнале есть «AllocateAddressRegion refused (0x1803)».\nАвто: 8 ГБ для версии игры, с которой профиль не проверяли, и ничего для проверенной.\nЕсли игре всё ещё не хватает, увеличьте (16, 24 …). Память это не занимает и на скорость не влияет.',
    # the Games tab
    'wip': 'частично', 'boots': 'запускается', 'supported': 'поддерживается', 'not supported': 'нет в списке', 'ios only': 'только iOS', 'Status': 'Статус', 'Title ID': 'Title ID', 'Tested on': 'Где проверена',
    'Games ported to Android. <b>playable</b>, <b>wip</b> (plays, with parts missing) and <b>boots</b> ones can be ported; any other game can still be tried with Experimental on the Port tab.':
        'Игры, которые в nx2android уже проверяли на Android: <b>играбельна</b>, <b>частично</b> (играть можно, но не всё готово) и <b>запускается</b>. Остальные игры можно попробовать из «Библиотеки».',
    # the Saves tab
    "A ported game's save between the device and this PC. The app keeps its exports in its files folder on the device (<code>Android/data/&lt;package&gt;/files/saves</code>), one folder each, the save's files as they are: the layout a console's save tools copy, so a console's save folder imports as it is. The game's pause menu has Export save and Import save too. Exporting or importing here stops the app on the device; an import exports the save it replaces there first.":
        'Перенос сохранений между устройством и компьютером. Копии лежат в папке приложения на устройстве (<code>Android/data/&lt;пакет&gt;/files/saves</code>), каждая в своей папке и в том же виде, что у программ для сохранений на приставке, поэтому папка с приставки подходит без изменений. То же умеет меню паузы в игре. Перенос отсюда останавливает игру на устройстве, а сохранение, которое заменяется, сначала копируется там же.',
    'Game on the device:': 'Игра на устройстве:', 'Save folder': 'Папка сохранения', 'Made': 'Создано', 'Files': 'Файлов', 'Size': 'Размер', 'Export the save to the PC…': 'Скопировать сохранение на компьютер…',
    'Copy the chosen folder to the PC…': 'Скопировать выбранную папку…', 'Import a save folder…': 'Загрузить папку…', 'Import a .zip…': 'Загрузить .zip…', 'no ported game on the device': 'на устройстве нет собранных игр',
    'looking for the device…': 'ищу устройство…', 'reading the save folders…': 'читаю папки сохранений…', '(+ device save)': '(+ сохранение устройства)',
    "No save folders on the device yet: export one (here, or from the game's pause menu).": 'На устройстве ещё нет папок с сохранениями: создайте копию здесь или в меню паузы игры.',
    'Exported to {folder}': 'Скопировано в {folder}', 'Imported {name}. Open the game on the device.': 'Загружено: {name}. Откройте игру на устройстве.',
    'The save it replaced is {backup} on the device.': 'Прежнее сохранение осталось на устройстве: {backup}.', 'Folder to put the save in': 'Куда положить сохранение', 'Choose a save folder in the list first.': 'Сначала выберите папку в списке.',
    "exporting {package}'s save (the app is started on the device to copy it out)…": 'копирую сохранение {package} (для этого игра запускается на устройстве)…', 'copying {name}…': 'копирую {name}…', 'importing {name}…': 'загружаю {name}…',
    'The save as a .zip': 'Сохранение в .zip', 'The save folder (its files at the top)': 'Папка сохранения (файлы сразу внутри)', 'Import the save': 'Загрузить сохранение', 'It failed: {why}': 'Не вышло: {why}',
    "{name} becomes {package}'s save on the device. The app is stopped; the save it replaces is exported on the device first (a folder ending -before-import). Go on?":
        '{name} станет сохранением {package} на устройстве. Игра остановится, а прежнее сохранение сначала скопируется там же (папка с окончанием -before-import). Продолжить?',
    # the Setup tab
    'Requirements': 'Что нужно для сборки', 'Requirement': 'Что', 'Found': 'Найдено', 'Download missing tools': 'Скачать недостающее', 'Save and check': 'Сохранить и проверить',
    'A port needs the <b>Android NDK r27c</b>, the <b>.NET SDK 10</b> and, to install from here, Android <b>platform-tools</b>. <b>Download missing tools</b> fetches them from Google and Microsoft (about 1 GB) into your nx2kami folder; or install them yourself and set their paths below. Your <b>prod.keys</b> must come from your own Switch. Keys and game files never leave your computer except to your own device.':
        'Для сборки нужны <b>Android NDK r27c</b> и <b>.NET SDK 10</b>, а для установки на устройство ещё Android <b>platform-tools</b>. Кнопка <b>«Скачать недостающее»</b> берёт их у Google и Microsoft (около 1 ГБ) и кладёт в папку nx2kami. Можно поставить их самостоятельно и указать пути ниже. Ключи <b>prod.keys</b> должны быть с вашей приставки. Ключи и файлы игр уходят с компьютера только на ваше устройство.',
    'Android NDK folder': 'Папка Android NDK', 'Default output folder': 'Куда сохранять сборки', 'Firmware folder or .zip': 'Прошивка (папка или .zip)', 'Device (adb serial)': 'Устройство (номер adb)',
    'found automatically': 'найдётся само', "your console's system .nca files, for games that read system data": 'системные .nca вашей приставки, нужны только некоторым играм', 'the only connected device': 'единственное подключённое',
    'reading the download lists…': 'читаю списки загрузок…', 'the tools are ready': 'всё готово', 'the download failed': 'скачать не удалось', 'Nothing to download: every tool is there.': 'Скачивать нечего: всё уже есть.',
    'Could not read the download lists from Google and Microsoft. Check the internet connection and try again.': 'Не удалось прочитать списки загрузок Google и Microsoft. Проверьте интернет и попробуйте ещё раз.',
    'Download': 'Скачивание', 'license': 'лицензия', 'Download and unpack into your nx2kami folder:': 'Скачать и распаковать в папку nx2kami:',
    'They come from their makers under their own licenses: downloading them means you accept those.': 'Инструменты идут от их создателей под своими лицензиями. Скачивая их, вы эти лицензии принимаете.',
    'Python modules': 'Модули Python', 'Disk space': 'Место на диске', "the app icon from the game's icon": 'иконка приложения из иконки игры', 'NSZ / XCZ dumps (porter.dumps)': 'дампы NSZ / XCZ', 'the button icons in game text': 'значки кнопок в тексте игр',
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


OWN = {'Port': 'Собрать'}   # localize()'s: a button that shares its English word with a tab's name


def number(n): return f'{n:,}'.replace(',', '\u00a0') if language() == 'ru' else f'{n:,}'


def stage(name):   # a build stage's name; those that carry the name of a file or an engine go by their kind
    if language() != 'ru' or name in RU: return tr(name)
    return next((RU[k] for k, rx in (('shader capture', r'.* shader capture'), ('extract', r'extract .*')) if re.fullmatch(rx, name)), name)


def step(text):   # a stage's step without the numbers in it (the count beside it has them); in Russian '' for one without a translation: it is a detail, and the log has the rest
    if language() != 'ru': return text
    return RU.get(re.sub(r'(?<=ing )[\d,]+ ', '', text), '')


def localize(root):
    """The texts the widgets under root hold now, in the app's language"""
    if language() != 'ru': return
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit, QSpinBox, QTableWidget, QTreeWidget, QWidget
    ru = lambda s: OWN.get(s) or RU.get(s, s)
    for w in [root, *root.findChildren(QWidget)]:
        if w.toolTip(): w.setToolTip(ru(w.toolTip()))
        if w.accessibleName(): w.setAccessibleName(ru(w.accessibleName()))
        if isinstance(w, (QLabel, QAbstractButton)): w.setText(ru(w.text()))
        elif isinstance(w, QGroupBox): w.setTitle(ru(w.title()))
        elif isinstance(w, QLineEdit): w.setPlaceholderText(ru(w.placeholderText()))
        elif isinstance(w, QSpinBox): w.setSpecialValueText(ru(w.specialValueText())); w.setSuffix(ru(w.suffix()))
        elif isinstance(w, QComboBox):
            for i in range(w.count()): w.setItemText(i, ru(w.itemText(i)))
        elif isinstance(w, QTableWidget):
            for i in range(w.columnCount()): h = w.horizontalHeaderItem(i); h.setText(ru(h.text()))
        elif isinstance(w, QTreeWidget): w.setHeaderLabels([ru(w.headerItem().text(i)) for i in range(w.columnCount())])

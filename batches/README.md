Партии новых слов для сборки на GitHub Actions (.github/workflows/add-words.yml).
Новый файл `batches/<дата>.json` на main запускает сборку: слова в hebrew_words.json,
озвучка ElevenLabs (секрет HEBREW_CARDS_CLAUDE), колоды .apkg и спряжения.
Готовые колоды лежат в ветке `builds`, в папке с именем партии.

# Changelog

Newest versions come first. Each section becomes the release notes on GitHub.

## 0.9.0

On Mac and Steam Deck:

- **Translate from fifteen languages.** **Translate from** and **Translate to** are now two menus, with the same languages: English, Italian, Spanish, French, German, Portuguese, Dutch, Polish, Turkish, Russian, Ukrainian, Japanese, Korean, Simplified Chinese and Traditional Chinese. Each pair has its own glossary. On Deck, the panel says which language the game has in Steam, and downloads what reads it (1 to 14 MB). On Mac, the menu lists what your version of macOS can read. Saved profiles and glossaries stay as they were.
- **Cells, menus and names stay apart.** Each cell of an inventory or a table, each column of a menu and each choice of a list has its own translation, in its own place. The name of who speaks stays apart from the line. If it is not clear where a row should be split, it stays whole.
- **Amounts and icons stay in view.** A translation no longer covers a number or an icon beside the text, even when it was not read.
- **Key names stay as they are.** `Tab`, `Shift` or `Ctrl` alone on a screen are no longer translated, so they match your keyboard.
- **Translations take the shades of the game.** Over a drawn background, the label follows the shades around the text and has soft edges. On an even background it keeps one color, as before.
- **Larger text.** **Text size** goes from **Same as the game** to `200%`. Titles stay larger than the text below them, and the entries of a list keep the same size. A fixed size you had already chosen still works.
- **Easy to read.** A new font, Atkinson Hyperlegible, comes with Ludoglot and works offline. Japanese and Korean keep the system font.
- **Faster online pages.** With OpenAI `gpt-6-luna` and Claude `claude-haiku-5-5`, reasoning is off when you choose the model. In one try on a Deck, 11 texts took about 3 s. You can change it in the settings.
- **On input notices one changed word.** When only one word of a sentence changes, such as *north* to *south*, the new sentence replaces the old one.
- **Google Translate without a key.** **Google Translate (free, unofficial)** is a new choice and never the default. The text of the game goes to Google, and you allow it in every session. The service may refuse requests or stop working. On a refusal Ludoglot pauses and says so. It does not try to get around it. One odd answer no longer ends the session.
- **Memory goes back to the game.** After ten minutes without a reading, the local model leaves memory. The next reading loads it again, and a press made meanwhile is not lost.

On Mac:

- **Question marks stay question marks.** A small `?` that was read as `7` at the end of an English question is put right. Names such as `Area7` stay.

On Steam Deck:

- **Translations up to three times as fast.** The local engine now uses the graphics chip of the Deck, and translates three texts at the same time. After the update, press **Update the engine** once (29.5 MB). Your model stays. If the graphics chip refuses the model, the processor does the work as before.
- **Less blinking.** In **Automatic**, the translation stays while the page behind it is the same, and a new page is usually noticed within a second. When only a part of the screen changes, the rest stays. Smoke and film grain over a still page no longer count as a change, and a new page shows whole instead of its buttons first.
- **No long wait for a full page.** In **Automatic**, the lines that are ready appear after four seconds at most, and the others join them.
- **Small buttons and framed text are read.** A dark button over a bright sky, or a text inside a thin frame, no longer disappears. Drawn buttons such as `(A)` and large logos are left as they are.
- **The same page is read the same way.** A line over a moving scene is no longer split, doubled or dropped from one reading to the next, and the numbered replies of a dialogue stay apart.
- **Text over drawings keeps its size.** A word that touches a drawing no longer makes its whole line larger, and the title of an ability check stays above its answer.
- **One button for the next step.** In the panel, the main button downloads the model, cancels or tries again, starts and stops. If something is missing, it takes you to **Model**. A first start needs three steps: download, confirm offline play and start.
- **A page for the settings.** The five tabs are gone. The panel keeps only what you need to play, and **Settings** opens a full page with **Model**, **Reading**, **Look**, **Keys** and **Words**, each with its own color. Every setting is still there, and saved profiles still work.
- **Models and services explained.** Each one has a row with a sentence and labels, such as **Offline**, **Recommended**, **Installed**, its size, **Free** or **Your key**.
- **A preview that changes at once.** **Look** shows an invented game beside the choices, drawn like the real translations. The opacity is now a slider.
- **Offline play is confirmed once for each game.** Sending text to a service is still asked in every session.
- **Shortcuts in view.** The panel names the buttons for **Translate** and **Hide/show**. When a combination is already in use, **Use them here** moves it to the new action and **Keep things as they are** changes nothing.
- **Clearer names.** **Reading preset** is now **When to translate**, as on Mac. **Hide translation** is now **Turn reading off**. Timing and reasoning effort are under **Advanced**.
- **No wait in Manual.** **Wait 5 seconds** no longer applies there, because **Manual** waits for your press.
- **Sleep frees the memory too.** The model leaves memory when the Deck sleeps, and comes back with the next reading.
- **Cleaner reading.** Unsure words far from the text of their row are not shown, a lone `I` is no longer lost in a sentence, and **Enhanced OCR** keeps soft scenery out of the letters.
- **Errors in their place.** A failed download is shown only for its own model. If a change could not be saved, **Start** tries to save it again.

After the update, go back in Decky and open Ludoglot again, or the old panel stays in view. These changes were tried on a real Steam Deck with four games, from English, Russian and German to six languages.

On Windows:

- **A first app, in testing.** You can download it, and it needs people to try it: it passes its automated tests but was never run on a real PC. It translates a window when you press **Ctrl+Alt+R**, with `Hy-MT3 1.8B` on your computer. It has no online services and no automatic modes yet. It is not signed, and needs the [Microsoft Visual C++ Redistributable (x64)](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist). The [Windows page](https://github.com/facste95/ludoglot/blob/main/docs/WINDOWS.md) says what it does and what is missing.

## 0.8.0

On Mac and Steam Deck:

- **Better translations with context.** Terms the model added by itself were applied as fixed rules, so common words such as `TOOLS` or `EQUIP` could break a sentence into pieces. Now only names are added, and they only advise the model. Your own rules are still always followed, and they are written in capitals when the text is.
- **Clearer requests.** The model receives whole sentences and simpler instructions. Labels of a menu no longer overwrite the notes on the story.
- **Simpler context.** Three options replace the previous nine: **Remember the dialogue**, **Suggest names** and **Accept names automatically**.
- **The page appears all at once.** Translations no longer show one by one. Ludoglot waits for the whole page, arranges it and then shows it.
- **Two steps for dialogue.** With `Hy-MT3 1.8B` or Google Translate and a second model for the context, the second model checks the dialogue with its notes on the scene. In **Manual** you see the page already corrected. A correction that loses a number, a button or one of your rules is ignored.
- **Translations the size of the original.** The text is as wide as in the game, and each paragraph keeps its place, its indentation and its space. If a translation is longer, all the text of the panel gets a little smaller together before it moves the others.
- **Cleaner zones of text.** A tip below a column, a title above its description, the price beside an item and each message of a chat are translated separately. A subtitle over a varied scene stays whole, and centered text stays centered.
- **Screens and Deep analysis are gone.** Text is grouped by its position and size, and images of the game are never sent to any service. Files of learned screens stay on disk and are not used. The optional vision component of Gemma is removed at the first start.
- `Hy-MT3 1.8B` no longer gives the previous line of a dialogue as the translation of the next one.
- Centered paragraphs with a short last line stay whole. Cached translations from earlier versions are recalculated on first use.

On Steam Deck:

- **Five tabs in Quick Access.** Play, Screen, Keys, Model and Words keep session controls and settings separate. Each shortcut has one menu for presets and recording, also for a keyboard or a mouse.
- **Faster dialogue.** With the local model `Hy-MT3 1.8B`, Ludoglot now remembers the lines before instead of reading them again for each new one. The next lines of a dialogue can arrive in almost half the time.
- **Shortcuts work in games.** Steam no longer reports buttons to plugins during a game, and hides the back buttons. Ludoglot now reads the controls of the Deck itself.
- **Shortcuts can share a button.** **R4** can translate while **L4 + R4** hides. Before, the panel refused the longer combination, and the reason was out of sight at the bottom.
- **Hide without stopping.** In **Manual**, **Hide/show** now only takes the translation off the screen and brings it back at once. **Translate** goes on working meanwhile. Before, it turned translation off until you pressed it again.
- **Retry in one press.** In **Manual**, after a failed translation, pressing **Translate** once tries again. Before, it took two.
- **The panel stays open.** With the current Steam, every drop-down menu closed Quick Access during a game, moved the focus and cancelled the recording of a shortcut. The menus of Ludoglot now open inside the panel, and **B** closes only the menu.
- **Changes are saved at once.** They no longer wait for **Start**, and the panel opens again on the same tab, with the focus on it.
- **API keys are hidden again.** The current Steam showed them as plain text in their field.
- **Notices over the game.** A short line shows loading, the shortcut to press, reading, translating, no text and translation off.
- **Closes at once.** When you update or remove the plugin, Decky Loader 4 could keep it busy and then end it by force after five seconds. It now closes in order, in a moment.
- **Gentler screen reading.** Gamescope can crash when a reader connects or leaves. One connection now serves every session and is paused between readings. It no longer fills the system log.
- **Choose an area on a picture of the game.** Move and resize with the D-pad or drag on the screen. A grid works when no picture is available.
- **Downloads and online services work again.** With Decky Loader 4, every secure connection failed, because its Python did not find the certificates of SteamOS.
- **Start works with the current Steam.** An update of Steam removed two functions that Ludoglot needed, so **Start** stayed blocked and most settings were hidden.
- **Sleep and wake-up.** The session pauses when the Deck goes to sleep and goes on by itself when it wakes up.
- **Saved glossary choice.** When you pick a glossary from another game, it stays selected after a restart.
- **Lighter in automatic modes.** A still screen is no longer read again and again, leaving more processor for the game.
- The installed models take much less space in the panel.
- **Saved API keys.** Keys, and the address of a compatible server, stay after a restart and are shared by every game. They are in a file that only your user can open, without encryption.
- **Translation cache.** **Keep on this Deck** reuses the translations of a game in later sessions. It is off at first.
- Without a game open, the panel says where its settings are.
- **Cleaner reading.** Drawings are no longer read as short words, buttons far apart are separate, and red or orange text on a dark panel is read. **Enhanced OCR** is on for new games.

On Mac:

- **Saved API keys.** The new **Accounts** tab keeps the keys in the macOS Keychain, for every profile and mode. Changing service no longer loses the key or the chosen model. After an update, macOS may ask for permission to read them.
- **Hide translations.** `⌃⌥X` removes the translations while the session goes on. In the automatic modes they return with new text, or when you press `⌃⌥R`.
- **Last words are not lost.** Accurate reading could drop or garble the end of a line, such as `case?"`, or skip a line it was not sure of. Now it reads that line again.
- **Even text.** Every paragraph of a panel has the same size and the same distance between its lines.
- **Remove all** in **Glossary** clears the terms added by the model.
- Translations now appear in your own screenshots and recordings.

## 0.7.0

On Mac:

- **No lost presses.** If you press `⌃⌥R` while the model or accurate reading is getting ready, the page is translated as soon as possible. A second press no longer cancels a translation in progress.
- **Start again from the game.** `⌃⌥T` can stop and start more than once. Consents now last until you quit Ludoglot or change what they cover, and a missing one is named.
- **Status over the game.** A small symbol at the top right shows that Ludoglot is reading or translating, or says why it is not. You can turn it off in **Window**.
- **Activity.** A list you can show or hide says what Ludoglot is doing, with times and errors and without game text.
- **Clearer settings.** Each reading mode says when it translates. **Deep analysis** moved to **Modes**, next to an explanation of what each analysis changes. Shortcuts are only in **Shortcuts**.
- **Screens on or off.** **Use learned screens** ignores the saved screens without deleting them. The **Screens** tab is shorter and can forget every screen at once.

On Mac and Steam Deck:

- **Better screens.** Deep analysis names a page from its own content, so a list of keys is `Controls` and not `Settings`. Learn a screen again to correct an old name.
- A choice that contains a stressed word, such as `*very* mysterious`, is no longer split in two.

## 0.6.0

- **Dialogue in context.** Hy-MT3 receives the last translated lines together with the new one, so gender, pronouns and ambiguous words follow the conversation. Ludoglot also tells apart swapped menu entries and sentences still being written, and checks quantities more closely.
- **Lighter on Mac.** The app is now compiled with optimizations, skips frames that have not changed and redraws its window only when something changes. On an open *Writ of Flight* menu, with accurate reading, its processor use fell from about 37% of one core to 7% while reading at intervals, from 17% to 2% with **On input**, and from 14% to 1% when paused.
- **Faster pages.** On a page with 96 labels, preparing the layout takes about a third of the time. Large glossaries weigh much less on each reading.
- **Shortcuts on Steam Deck.** Each action accepts a controller combination and one from a keyboard, a mouse or another device. A third shortcut, off at first, stops the session or opens Decky. A combination contained in another one is refused.
- **More reliable.** Stopping during a request closes every process it started. A failed or late answer no longer affects the lines after it, and a damaged settings file no longer blocks the start.
- Translations cached by earlier versions are recalculated on first use. Glossaries and screens remain available.

## 0.5.0

- In dialogue, Ludoglot recognizes the names of speakers and some multi-word places. In Italian, the player shown as `YOU` becomes `TU`. Your own glossary takes precedence.
- Hy-MT3 spreads local requests according to text length. In Italian, some save, load and settings entries are translated directly when the screen gives several matching clues.
- On Mac, panels share the space between the edges. When a translation gets longer, the column first reduces the space between paragraphs and then the text size.
- Long pages stay visible for 3.5 to 18 seconds, depending on the amount of text. On Deck, labels scroll by whole lines and a new reading starts from the beginning.
- Cached translations from earlier versions are recalculated on first use. Saved glossaries and screens remain available.
- The Mac app has its own icon. Its engine is built without the web interface of `llama.cpp`, which Ludoglot never used.
- Ludoglot's code is under the MIT license. The packages contain the licenses of the components they include.

## 0.4.6

- **Room for translations.** Before widening a label, Ludoglot looks for edges and icons on either side of the original text. Neighboring labels share the free space and also respect prices and values left in the original language. On Mac, a paragraph too long for its panel continues on further pages.
- **Colors.** Automatic text aims for a [contrast of at least 4.5 to 1](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) against the estimated background. When possible it lightens or darkens the original hue. Transparency and manual colors can lower the actual contrast.
- **Quality.** OCR readings are cleaned up, and keys, key combinations and placeholders are protected. Hy-MT3 checks numbers, retries repetitive answers and uses specific Italian terms when it recognizes the labels of the controls or of the Expansion screen. Your own glossary takes precedence. Translations cached before 0.4.6 will be recalculated.
- **Google.** Choose the local limit in **Modes → Translation → Character limit per session**. It starts at 10,000 characters and resets with each new session. Check your [monthly quota](https://cloud.google.com/translate/pricing) separately. To avoid metered services, use Hy-MT3 and leave external analysis off.
- **Tests.** The [checks on Mac](docs/MACOS.md) include *Disco Elysium* and *Writ of Flight*. The [Deck plugin](docs/STEAM-DECK.md) was tested in simulation.

## 0.4.5

- **Google Translate · Cloud API** in **Modes → Translation** on Mac and Deck. It uses [Cloud Translation Basic v2](https://docs.cloud.google.com/translate/docs/reference/rest/v2/translate) with your own key and consent for the session. It can involve [per-character costs](https://cloud.google.com/translate/pricing). The translator receives English text only. OCR stays local and Hy-MT3 remains the default.
- **Enhanced OCR on Deck** in **Screen**. It raises contrast area by area and enlarges the text for Tesseract. It is optional because it uses more CPU. Overlay coordinates and colors follow the original image.
- **Small text on Mac.** Capture keeps Retina pixels. Images up to 2.3 megapixels are enlarged before reading. Apple Vision receives the English entries of the game's glossary as hints, which helps with proper names and places.
- **Controls and changing data.** Google and Hy-MT3 leave keys such as `[A]` and `[RB]` and placeholders such as `{count}` untouched. When screens are compared, a changed key, price or negation can make a sentence count as new even if the rest is identical.
- **Checks.** On Mac, a test with synthetic windows and Hy-MT3, plus a new reading of 14 *Disco Elysium* captures with the three layouts already saved. The Google test uses simulated answers and covers the ten target languages, multiple requests, errors and consent.

## 0.4.0

- **One column, one panel.** The lines, choices and descriptions of a column share one background and one size. Menu entries and buttons stay separate.
- **Recognizes the screen.** **Deep analysis** names the screen (`Dialogue`, `Pause menu - Settings`) and its areas, and measures their positions and colors. From the next time on, recognition happens on the device in about a millisecond, with no model and no requests. It works with every reading mode.
- **The game's colors.** Each text uses the color and background of the original, corrected only if unreadable. On Mac, you can set your own colors for each area in **Screens**.
- **On input.** Ludoglot reads after every key, click or controller button, with no fixed interval. It hides translations during prolonged action.
- **Turn off and on again.** A button and a shortcut stop reading and translation in every mode, without unloading the model.
- **Free choice of shortcuts.** Record the combinations you want from the keyboard or the connected controller, which appears under its own name.
- **Less flicker.** On a still screen, small differences between readings no longer change the translated text.

## 0.3.0

- **Translates paragraphs, not lines.** The lines of a speech or a choice are joined before translation. Menu entries stay separate.
- **Answers sooner.** Requests start together, each block appears as soon as it is ready, and the local model shows text while writing it.
- **Deep analysis.** In manual reading, a model learns the layout of each screen once. After that, grouping happens on the device with no further requests.
- **A single command.** With a translation on screen, the next press translates the new text. If the page is the same, it hides the translation.
- **An error does not end the session.** In manual reading you see the reason and can repeat the command.
- **No automatic style analysis.** Your choices of font, size, colors and opacity remain in **Base style**.

## 0.2.0

- First version named Ludoglot, for macOS and Decky. Custom areas, the **Modes** section, and a glossary with your own rules and the model's.

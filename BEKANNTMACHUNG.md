# Bekanntmachen – fertige Texte

Kurz, ehrlich, ohne Werbegeschrei. Vor dem Posten prüfen, ob der Ort Regeln für Eigenwerbung hat
(viele Communities haben einen „Showcase“- oder „Self-Promotion“-Faden – dort zuerst).

**Reihenfolge, die am ehesten etwas bringt:** Bazzite-/Fedora-Community → deutschsprachige Linux-Foren → Reddit.

## Deutsch (Community/Forum)

> **Fox AI Launcher – Oberfläche für Claude Code, Pi Agent und OpenCode**
>
> Ich habe eine Desktop-App gebaut, weil mir die Terminal-Arbeit an mehreren Sitzungen zu unübersichtlich war:
> alle Sitzungen in einer Liste mit Verlauf, Suche, Anhängen und Kostenanzeige. Läuft auf Bazzite/Fedora Atomic,
> alles im Benutzerordner, kein `sudo`.
>
> Was mir wichtig war: das Ding fragt, bevor es etwas anfasst. Vor jedem Befehl und jeder Dateiänderung kommt eine
> Rückfrage, im Automatikmodus hält es vor Löschen und Überschreiben an, und ein Schalter erlaubt es nur innerhalb
> des Projektordners. Schlüssel liegen mit Rechten `600` außerhalb des Ordners und stehen nicht in der Umgebung
> der Befehle.
>
> Freie Software, MIT: https://github.com/Tomripper/fox-ai-launcher
> Einrichtung: `bash install.sh`, danach steht es im Startmenü. Rückmeldungen gern als Issue – freue mich über
> Hinweise, was fehlt oder hakt.
>
> (Freiwillig, ohne Gegenleistung: Spendenlink ist im README. Das Projekt ist ein Einzelprojekt, kein Produkt.)

## Englisch (Reddit, internationale Communities)

> **Fox AI Launcher – a GUI for Claude Code, Pi Agent and OpenCode on Linux**
>
> Built because juggling several terminal sessions was getting messy: one window with the session list, history,
> attachments and per-session cost. Runs on Bazzite/Fedora Atomic, everything inside the home folder, no `sudo`.
>
> It asks before touching anything: a prompt for every command and file change, a mode that stops before deletes
> and overwrites, and an option to auto-allow only inside the project folder. API keys live outside the folder
> with mode `600` and are not exported into the shell of the commands.
>
> Free software, MIT: https://github.com/Tomripper/fox-ai-launcher
> Install: `bash install.sh`, then launch it from the menu. Feedback and issues welcome – happy to hear what is
> missing or broken.
>
> (Donations optional, link in the README. Single-person hobby project.)

## Wo posten

* **Bazzite-Discord / Universal Blue** – „Showcase“-Kanal, deutsch oder englisch wie dort üblich.
* **Fedora-Forum / fedora-discussion** – Unterforum „Fedora Atomic“ bzw. „Desktops“.
* **Reddit** – r/linux (Regeln: Selbstwerbung meist nur im Sonntagsfaden), r/Fedora, r/linuxquestions.
* **Fedora/Flatpak-Unterseiten** – falls die App irgendwann als Flatpak vorliegt, dort erneut.
* **Deutsch** – linux-community.de, debianforum.de (auch wenn kein Debian: „Sonstige Distributionen“).

## Was Rückfragen sicher bringt (vorher eintragen)

* Screenshot ist im README – ohne Bild wird kaum jemand hinschauen.
* „Läuft nur mit Zusatz“ aus der Anleitung im Beitrag erwähnen: `claude`, `pi` oder `opencode` müssen installiert
  sein, und ein Schlüssel oder Abo muss vorhanden sein. Sonst kommt „startet nicht“ als erstes Feedback.
* Ein bis zwei Beispiele, wofür du es benutzt (bei mir: Projektarbeit mit mehreren Sitzungen parallel).
* Ehrlich sagen, dass es unfertig ist. Wer „fertig“ verspricht, bekommt Fehlerberichte mit Enttäuschung.

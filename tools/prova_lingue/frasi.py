# Audislate - Copyright (C) 2026 Vania2499 <172030025+Vania2499@users.noreply.github.com>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Frasi di prova inventate (nessun testo di libri) per la misura del passo 1 sulle altre lingue.

Ogni voce: (categoria, testo). Le categorie sono quelle del resoconto: card, mille, ord, anno, data, ora, valuta,
perc, dec, abbr, romano.
"""
from __future__ import annotations

FRASI: dict[str, list[tuple[str, str]]] = {
    "en": [
        ("card", "The old library had 27 rooms and 4 staircases."),
        ("mille", "In total, 1,250 visitors came during the first week."),
        ("ord", "She finished 3rd in the race, just behind the 1st and 2nd."),
        ("ord", "It happened on the 21st floor of the building."),
        ("anno", "The bridge was completed in 1998 and repaired in 2015."),
        ("data", "The letter is dated 15 March 2024."),
        ("ora", "The train leaves at 10:30 and arrives at 14:05."),
        ("valuta", "The ticket costs $45.50, but the guide is only $12."),
        ("perc", "About 35% of the readers finished the book."),
        ("dec", "The path is 3.5 miles long and the temperature was 21.4 degrees."),
        ("abbr", "Dr. Brown and Mr. Smith met Mrs. Jones on St. James Street, etc."),
        ("abbr", "See p. 45, Fig. 3 and ch. 7 for details, e.g. the first map."),
        ("romano", "Chapter XIV begins with a storm."),
    ],
    "fr": [
        ("card", "La vieille bibliothèque avait 27 salles et 4 escaliers."),
        ("mille", "Au total, 1 250 visiteurs sont venus pendant la première semaine."),
        ("ord", "Elle a fini 3e de la course, juste derrière le 1er et la 2e."),
        ("ord", "Cela s'est passé au 21e étage de l'immeuble."),
        ("anno", "Le pont a été terminé en 1998 et réparé en 2015."),
        ("data", "La lettre est datée du 15 mars 2024."),
        ("ora", "Le train part à 10:30 et arrive à 14:05."),
        ("valuta", "Le billet coûte 45,50 €, mais le guide ne coûte que 12 €."),
        ("perc", "Environ 35 % des lecteurs ont fini le livre."),
        ("dec", "Le chemin fait 3,5 km de long et il faisait 21,4 degrés."),
        ("abbr", "M. Dupont et Mme Martin ont rencontré Mlle Leroy rue St-Jacques, etc."),
        ("abbr", "Voir p. 45, fig. 3 et chap. 7 pour les détails, p. ex. la première carte."),
        ("romano", "Chapitre XIV commence par une tempête."),
    ],
    "es": [
        ("card", "La vieja biblioteca tenía 27 salas y 4 escaleras."),
        ("mille", "En total, 1.250 visitantes vinieron durante la primera semana."),
        ("ord", "Terminó 3.º en la carrera, justo detrás del 1.º y de la 2.ª."),
        ("ord", "Ocurrió en el piso 21.º del edificio."),
        ("anno", "El puente se terminó en 1998 y se reparó en 2015."),
        ("data", "La carta tiene fecha del 15 de marzo de 2024."),
        ("ora", "El tren sale a las 10:30 y llega a las 14:05."),
        ("valuta", "La entrada cuesta 45,50 €, pero la guía solo cuesta 12 €."),
        ("perc", "Cerca del 35 % de los lectores terminó el libro."),
        ("dec", "El camino mide 3,5 km de largo y hacía 21,4 grados."),
        ("abbr", "El Sr. Pérez y la Sra. López conocieron a la Dra. Ruiz en la c/ Mayor, etc."),
        ("abbr", "Véase p. 45, fig. 3 y cap. 7 para más detalles, p. ej. el primer mapa."),
        ("romano", "Capítulo XIV empieza con una tormenta."),
    ],
    "de": [
        ("card", "Die alte Bibliothek hatte 27 Säle und 4 Treppen."),
        ("mille", "Insgesamt kamen in der ersten Woche 1.250 Besucher."),
        ("ord", "Sie wurde 3. im Rennen, knapp hinter dem 1. und dem 2."),
        ("ord", "Es geschah im 21. Stock des Gebäudes."),
        ("anno", "Die Brücke wurde 1998 fertiggestellt und 2015 repariert."),
        ("data", "Der Brief ist auf den 15. März 2024 datiert."),
        ("ora", "Der Zug fährt um 10:30 ab und kommt um 14:05 an."),
        ("valuta", "Die Karte kostet 45,50 €, der Führer aber nur 12 €."),
        ("perc", "Etwa 35 % der Leser haben das Buch zu Ende gelesen."),
        ("dec", "Der Weg ist 3,5 km lang und es waren 21,4 Grad."),
        ("abbr", "Dr. Müller und Hr. Schmidt trafen Fr. Weber in der Hauptstr. 5, usw."),
        ("abbr", "Siehe S. 45, Abb. 3 und Kap. 7 für Einzelheiten, z. B. die erste Karte."),
        ("romano", "Kapitel XIV beginnt mit einem Sturm."),
    ],
}

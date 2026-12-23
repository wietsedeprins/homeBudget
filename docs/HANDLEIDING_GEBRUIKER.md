# FinanceOS – Handleiding voor gebruikers

Versie 1.7. Deze handleiding is voor iedereen die FinanceOS gebruikt om de eigen financiën of
die van het gezin op te volgen. Voor installatie, back-ups en serverbeheer: zie de
[handleiding voor de beheerder](HANDLEIDING_BEHEERDER.md).

## Inhoud

1. [Wat is FinanceOS?](#1-wat-is-financeos)
2. [Aanmelden](#2-aanmelden)
3. [De eerste keer: van KBC-export tot overzicht](#3-de-eerste-keer-van-kbc-export-tot-overzicht)
4. [Overzicht](#4-overzicht)
5. [Transacties](#5-transacties)
6. [Categorieën en regels](#6-categorieën-en-regels)
7. [Budgetten](#7-budgetten)
8. [Abonnementen (terugkerende betalingen)](#8-abonnementen-terugkerende-betalingen)
9. [Besparen](#9-besparen)
10. [Cashflow](#10-cashflow)
11. [Spaardoelen](#11-spaardoelen)
12. [Rekeningen](#12-rekeningen)
13. [Gezin](#13-gezin)
14. [Import](#14-import)
15. [Gegevens: exporteren en wissen](#15-gegevens-exporteren-en-wissen)
16. [Rapporten](#16-rapporten)
17. [Meldingen](#17-meldingen)
18. [Systeem](#18-systeem)
19. [Account en tweestapsverificatie](#19-account-en-tweestapsverificatie)
20. [Plan en betaling](#20-plan-en-betaling)
21. [Claude gebruiken](#21-claude-gebruiken)
22. [Veelgestelde vragen](#22-veelgestelde-vragen)

---

## 1. Wat is FinanceOS?

FinanceOS leest de verrichtingen van je KBC-privérekeningen in vanuit de CSV-export van KBC
Touch. Het deelt ze in categorieën in, herkent vaste betalingen en toont waar je geld naartoe
gaat. Je kunt budgetten, spaardoelen en een cashflowvoorspelling opvolgen.

Wat FinanceOS **niet** doet:

- Het vraagt nooit je KBC-codes, kaartlezer of itsme en logt nooit in bij KBC.
- Het doet geen betalingen of overschrijvingen en wijzigt niets bij je bank.
- Het toont geen live saldi. Elk saldo is het **laatst geïmporteerde**: zo actueel als je
  laatste export.

Alle berekeningen gebeuren in FinanceOS zelf, met exacte bedragen tot op de cent. Ook Claude
(de AI-assistent, zie deel 21) rekent niet zelf, maar leest de cijfers uit FinanceOS.

## 2. Aanmelden

Open het adres dat je beheerder je gaf, bv. `https://homebudget.int.<domein>`. Thuis op de Mac
is dat `http://127.0.0.1:3000`.

- **Gebruikersnaam of e-mailadres** en je **wachtwoord** (minstens 12 tekens). Dit is je
  FinanceOS-account, niet je KBC-login.
- Staat **tweestapsverificatie** aan, dan vraagt FinanceOS daarna een code van 6 cijfers uit je
  authenticator-app. Ben je je telefoon kwijt, gebruik dan een van je herstelcodes (deel 19).
- Na vijf mislukte pogingen moet je even wachten. Dat beschermt tegen het raden van
  wachtwoorden.
- **Afmelden** doe je onderaan de zijbalk. Een sessie vervalt na 12 uur.

### Uitgenodigd door een gezinslid

Je kreeg een link `…/uitnodiging?token=…`. Open die, kies een gebruikersnaam en een wachtwoord,
en je bent meteen aangemeld in dat gezin. De link werkt één keer en is 7 dagen geldig; vraag
anders een nieuwe.

### Zelf registreren (enkel op een publieke dienst)

Op een publieke installatie staat op het aanmeldscherm **Nieuw gezin registreren**:

1. Vul de naam van je gezin, een gebruikersnaam, je e-mailadres en een wachtwoord in.
2. Aanvaard de voorwaarden en de privacyverklaring.
3. Open de link in de e-mail om je adres te bevestigen. Pas daarna kun je aanmelden.
4. Je bent beheerder van je gezin en begint met een gratis proefperiode.
5. Stel meteen tweestapsverificatie in (deel 19): dat is verplicht voor beheerders.

### Wachtwoord vergeten

Klik op **Wachtwoord vergeten?** en geef je e-mailadres. Je krijgt een link die 1 uur geldig
is. Na het kiezen van een nieuw wachtwoord word je overal afgemeld. Werkt FinanceOS zonder
e-mail (bv. enkel thuis), dan zet de beheerder je wachtwoord opnieuw.

## 3. De eerste keer: van KBC-export tot overzicht

1. **Exporteer in KBC Touch** (op de computer): open de rekening → verrichtingen → kies de
   periode (bv. de laatste 12 maanden) → exporteren als **CSV**. Doe dit voor elke rekening.
2. **Importeer** in FinanceOS op de pagina **Import**: kies het bestand. Je ziet hoeveel
   verrichtingen nieuw zijn en hoeveel al bekend.
3. Ga naar **Rekeningen** en geef elke rekening een naam en een soort (zicht, spaar,
   gezamenlijk, andere).
4. Kijk bij **Transacties** welke verrichtingen nog geen categorie hebben en deel ze in. Maak
   waar zinvol een regel, zodat gelijkaardige verrichtingen voortaan vanzelf goed komen.
5. Stel bij **Budgetten** een maandbudget in voor de categorieën die je wilt opvolgen.

Daarna volstaat het om regelmatig (bv. elke week of maand) een nieuwe export te importeren.
Overlappende periodes zijn geen probleem: dubbele verrichtingen worden herkend en overgeslagen.

## 4. Overzicht

De startpagina toont voor de gekozen maand:

- inkomsten, uitgaven en het resultaat;
- het saldo per rekening, met de datum van de laatste import;
- uitgaven per categorie en het verloop over de maanden;
- inzichten, zoals een maand met meer uitgaven dan gemiddeld of een budget dat bijna op is.

Bovenaan kies je de **maand** en welke **rekeningen** meetellen: alle rekeningen, één soort
(bv. enkel zichtrekeningen) of één rekening. Verborgen rekeningen tellen nooit mee (deel 12).

## 5. Transacties

Alle ingelezen verrichtingen, met filters op periode, rekening, categorie, bedrag en zoektekst.

- **Categorie wijzigen**: kies een andere categorie bij de verrichting. Een manuele keuze wordt
  nooit meer automatisch overschreven.
- **Regel maken** vanuit een verrichting: FinanceOS deelt dan voortaan alle verrichtingen met
  bv. dezelfde tegenpartij of omschrijving zo in.
- Rekeningnummers zie je enkel gemaskeerd (`BE** **** **** 1234`).

## 6. Categorieën en regels

Op **Categorieën** beheer je je indeling.

- **Standaardcategorieën** (boodschappen, wonen, vervoer, …) staan er al. Je kunt eigen
  categorieën toevoegen voor uitgaven, inkomsten of overboekingen tussen je eigen rekeningen.
- **Regels** zeggen: "als de omschrijving of tegenpartij dit bevat, dan deze categorie". Regels
  met een hogere prioriteit gaan voor. Na het wijzigen van regels deelt FinanceOS alle
  verrichtingen opnieuw in, behalve de verrichtingen die je zelf hebt ingedeeld.
- **Overboekingen** tussen je eigen rekeningen tellen niet als uitgave of inkomen.

## 7. Budgetten

Stel per categorie een maandbedrag in. Je ziet per maand hoeveel al uitgegeven is en hoeveel
er overblijft. Een budget dat bijna op is (80 %) of overschreden, geeft een melding. Ook hier
kies je welke rekeningen meetellen.

## 8. Abonnementen (terugkerende betalingen)

FinanceOS herkent vaste betalingen en inkomsten: huur, loon, energie, streaming, verzekeringen,
… Je ziet per reeks het bedrag, het ritme (maandelijks, per kwartaal, …) en de volgende
verwachte datum.

- **Prijswijziging**: stijgt een vast bedrag, dan krijg je een melding.
- **Niet terugkerend?** Negeer de reeks, dan telt ze niet mee in de cashflowvoorspelling.

Deze pagina gaat over je eigen vaste betalingen. Het abonnement op FinanceOS zelf staat bij
**Plan en betaling** (deel 20).

## 9. Besparen

FinanceOS zoekt besparingskansen en toont telkens de cijfers erachter:

- dubbele of overlappende abonnementen (bv. twee streamingdiensten);
- prijsstijgingen van vaste betalingen;
- categorieën waarin je meer uitgeeft dan je eigen gemiddelde;
- bankkosten.

Elke kans heeft een bedrag per maand en per jaar en een zekerheid. Is een kans niet relevant,
verberg ze dan. Nieuwe kansen vanaf € 50 per jaar geven een melding.

## 10. Cashflow

Het verwachte saldo voor de komende **30, 60 of 90 dagen**, per rekening of samen.

- **Vertrekpunt**: het laatst geïmporteerde saldo.
- **Daarbij** komen je terugkerende inkomsten en uitgaven, plus het gemiddelde van je
  variabele uitgaven van de voorbije 90 dagen.
- Je ziet het **laagste punt**, het verloop per week en elk verwacht vast bedrag.
- Dreigt een rekening onder haar **drempel** te zakken (standaard € 0, in te stellen bij
  Rekeningen), dan krijg je een waarschuwing.

Het is een prognose, geen zekerheid. Hoe recenter je laatste import, hoe beter de voorspelling.

## 11. Spaardoelen

Maak een doel met een naam, een doelbedrag en eventueel een datum en een spaarrekening.
FinanceOS toont de voortgang en hoeveel je per maand nog opzij moet zetten.

## 12. Rekeningen

- **Naam en soort** per rekening.
- **Verbergen**: een verborgen rekening telt niet mee in overzichten, budgetten, besparingen,
  cashflow en wat Claude ziet. De verrichtingen blijven zichtbaar bij Transacties.
- **Drempel** voor de cashflowwaarschuwing.
- **Gezinslid**: bij wie de rekening hoort, of gezamenlijk (deel 13).
- **Privé of gedeeld**: een privérekening zien andere gebruikers van je gezin enkel als
  totaal, nooit verrichting per verrichting.
- **Verwijderen**: wist de rekening en al haar verrichtingen, na het opnieuw ingeven van je
  wachtwoord. Een nieuwe import maakt de rekening opnieuw aan.

## 13. Gezin

### Gezinsleden en analyse

- Voeg **gezinsleden** toe en koppel bij Rekeningen elke rekening aan een persoon of duid ze
  aan als gezamenlijk.
- Je ziet **inkomsten en uitgaven per persoon**, de **gezinskosten per categorie** en de
  **verdeling van de gezamenlijke kosten**: gelijk, volgens afgesproken percentages of naar
  inkomen.
- Heeft je partner een rekening bij een andere bank, geef dan dat rekeningnummer op. Stortingen
  van die rekening worden dan herkend als zijn of haar bijdrage. Het nummer wordt enkel
  gemaskeerd en versleuteld bewaard.

### Gebruikers en rollen

- **Beheerder**: kan uitnodigen, rollen wijzigen, gegevens wissen en het plan kiezen.
- **Lid**: kan alles bekijken en bijhouden, maar niet beheren.
- **Iemand uitnodigen** (beheerder): maak een uitnodigingslink en geef die door. Koppel de
  nieuwe gebruiker daarna aan een gezinslid, zodat FinanceOS weet welke rekeningen van wie zijn.

## 14. Import

- **Bestand kiezen**: een CSV-export van KBC Touch.
- **Automatisch**: legt de beheerder bestanden in de importmap op de server, dan leest
  FinanceOS ze binnen enkele minuten zelf in (melding bij Meldingen).
- **Alles of niets**: bevat een bestand een ongeldige rij, dan wordt niets opgeslagen en zie je
  per rij wat er mis is (zonder bedragen of rekeningnummers in de foutmelding). Exporteer dan
  opnieuw, liefst zonder het bestand eerst in Excel te openen.
- **Dubbels**: al bekende verrichtingen worden overgeslagen, ook bij een overlappende periode.
- **Import ongedaan maken**: verwijdert alle verrichtingen van die import. Je kunt het bestand
  daarna opnieuw importeren.
- **Limiet van je plan**: op een publieke dienst wordt een import geweigerd als hij meer
  rekeningen zou toevoegen dan je plan toelaat (deel 20).

## 15. Gegevens: exporteren en wissen

- **Exporteren**: verrichtingen als CSV voor Excel of Numbers, per rekening en periode.
  Rekeningnummers zijn gemaskeerd.
- **Alles wissen** (beheerder): verwijdert alle rekeningen, verrichtingen en imports van je
  gezin, na het ingeven van je wachtwoord en de bevestigingstekst. Je login, categorieën,
  regels, budgetten, spaardoelen en gezinsleden blijven bewaard.

Exporteren en wissen kan altijd, ook als het abonnement verlopen is.

## 16. Rapporten

Zodra een maand volledig geïmporteerd is, bewaart FinanceOS het **maandrapport**: inkomsten,
uitgaven, categorieën, budgetten en opvallende veranderingen. Je kunt elk rapport ook manueel
maken en als Markdown downloaden.

## 17. Meldingen

De zijbalk toont het aantal ongelezen meldingen, bijvoorbeeld:

- budget bijna op of overschreden;
- prijswijziging van een vaste betaling;
- verwacht saldo onder de drempel;
- lang geen import meer;
- een import of back-up mislukt;
- je proefperiode of abonnement loopt af.

Meldingen bevatten nooit volledige rekeningnummers of individuele verrichtingen.

## 18. Systeem

Technische status voor wie wil meekijken: laatste import, laatste back-up en hersteltest, en
de geplande taken. Een rode status betekent dat er iets aandacht vraagt; meld het aan je
beheerder.

## 19. Account en tweestapsverificatie

Op **Account**:

### Tweestapsverificatie (aangeraden voor iedereen)

1. Installeer een authenticator-app op je telefoon of gebruik je wachtwoordbeheerder.
2. Klik op **Instellen** en geef je wachtwoord.
3. Voeg FinanceOS toe in de app met de getoonde sleutel, of tik op de link op je telefoon.
4. Geef de code van 6 cijfers uit de app en klik op **Bevestigen en inschakelen**.
5. **Bewaar de 10 herstelcodes** meteen veilig, bv. in je wachtwoordbeheerder. Ze worden
   maar één keer getoond. Elke code werkt één keer, als je je telefoon kwijt bent.

Bijna geen herstelcodes meer? Klik op **Nieuwe herstelcodes**. Uitschakelen vraagt je
wachtwoord en een geldige code. Op een publieke dienst is tweestapsverificatie verplicht voor
beheerders: zonder kun je je gezin niet beheren.

### E-mailadres en wachtwoord

- **E-mailadres** wijzigen vraagt je wachtwoord; bevestig het nieuwe adres via de link in je
  mailbox. Je e-mailadres dient voor wachtwoordherstel en meldingen over je abonnement.
- **Wachtwoord wijzigen**: andere apparaten worden daarbij afgemeld.

## 20. Plan en betaling

Enkel op een publieke dienst met abonnementen. Thuis zie je hier "Geen abonnement nodig".

| Plan | Prijs | Gebruikers | Rekeningen |
|---|---|---|---|
| Proef | gratis, 30 dagen | 6 | onbeperkt |
| Basis | € 3 per maand | 2 | 4 |
| Plus | € 6 per maand | 6 | onbeperkt |

(De uitbater kan prijzen en limieten aanpassen; de pagina toont altijd de actuele.)

- **Plan kiezen** (beheerder): je gaat naar de beveiligde betaalpagina van Mollie (Bancontact,
  kaart, …). FinanceOS ziet of bewaart geen betaalgegevens. Binnen een minuut staat je plan op
  "Actief"; daarna betaal je automatisch elke maand.
- **Mislukte betaling**: je krijgt een melding en de status wordt "Betaling achterstallig".
- **Opzeggen**: geen nieuwe betalingen meer; je houdt toegang tot het einde van de betaalde
  periode.
- **Verlopen**: 7 dagen na het einde van de proef of de betaalde periode wordt je gezin
  **alleen-lezen**. Je kunt alles nog bekijken, exporteren en wissen, maar niet importeren of
  wijzigen tot je weer een plan kiest. Je gegevens worden nooit automatisch gewist.

## 21. Claude gebruiken

Heeft je beheerder Claude gekoppeld, dan kun je vragen stellen zoals:

- "Maak het maandrapport van vorige maand."
- "Waar ging mijn geld naartoe dit kwartaal?"
- "Waar kan ik besparen?"
- "Hoe staat mijn rekening eind volgende maand?"
- "Wie droeg dit jaar het meest bij aan de gezamenlijke rekening?"

Claude kan enkel **lezen**: niets wijzigen, importeren of betalen. Het ziet geen volledige
rekeningnummers en geen vrije mededelingen, en het krijgt bij voorkeur totalen. De cijfers komen
uit FinanceOS; Claude vermeldt de periode en de datum van de laatste import. Controleer
belangrijke beslissingen altijd zelf.

## 22. Veelgestelde vragen

**Mijn saldo klopt niet met de KBC-app.**
FinanceOS toont het saldo van je laatste import. Importeer een recente export.

**De import wordt geweigerd.**
Lees de foutmelding per rij. Meestal is het bestand bewerkt of in een ander formaat opgeslagen.
Exporteer opnieuw uit KBC Touch en importeer het bestand zonder het eerst te openen.

**Een verrichting staat in de verkeerde categorie.**
Wijzig de categorie bij Transacties en maak eventueel een regel.

**Ik zie de rekening van mijn partner niet in detail.**
Die rekening staat op privé. Je ziet enkel totalen; alleen de eigenaar kan dat wijzigen.

**"Je abonnement is verlopen".**
Je gezin is alleen-lezen. Een beheerder kiest een plan bij Plan en betaling.

**"Stel eerst tweestapsverificatie in".**
Als beheerder op een publieke dienst moet je eerst 2FA instellen bij Account.

**Telefoon met de authenticator-app kwijt.**
Meld je aan met een herstelcode, schakel tweestapsverificatie uit en stel ze opnieuw in met je
nieuwe telefoon. Geen herstelcodes meer? Vraag je beheerder.

**Ik zie een gele banner "Testomgeving".**
Je zit in de testomgeving met fictieve gegevens. Gebruik het adres van productie.

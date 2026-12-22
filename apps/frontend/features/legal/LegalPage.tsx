"use client";

import Link from "next/link";

import { type PublicInfo, fetchPublicInfo } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

/**
 * Sjablonen voor de privacyverklaring en de gebruiksvoorwaarden. De uitbater vult naam en
 * contact in via FINANCEOS_OPERATOR_NAME en FINANCEOS_CONTACT_EMAIL en laat de tekst nakijken
 * door een adviseur vóór de dienst publiek gaat.
 */
export function LegalPage({
  kind,
  load = () => fetchPublicInfo(),
}: {
  kind: "privacy" | "voorwaarden";
  load?: () => Promise<PublicInfo>;
}) {
  const info = useLoad(load);
  const operator = info.data?.operator_name || "[naam van de uitbater]";
  const contact = info.data?.contact_email || "[contactadres]";
  return (
    <article className="card legal">
      <p className="alert alert-warning" role="note">
        Sjabloon – laat deze tekst nakijken door een adviseur voordat je FinanceOS publiek
        aanbiedt.
      </p>
      {kind === "privacy" ? (
        <>
          <h1>Privacyverklaring</h1>
          <p>
            {operator} (contact: {contact}) is verwerkingsverantwoordelijke voor de gegevens in
            deze FinanceOS-dienst.
          </p>
          <h2>Welke gegevens</h2>
          <ul>
            <li>Account: gebruikersnaam, e-mailadres, wachtwoord (enkel als hash).</li>
            <li>
              Financiële gegevens die je zelf importeert (CSV-exports van je bank): verrichtingen,
              saldi, categorieën. Rekeningnummers worden gemaskeerd en als sleutel-hash bewaard.
            </li>
            <li>Abonnement: plan, status en betaalreferenties van Mollie (geen kaartgegevens).</li>
          </ul>
          <h2>Waarvoor</h2>
          <p>
            Enkel om de dienst te leveren: analyses, budgetten en rapporten voor jouw gezin. Geen
            verkoop, geen reclame, geen profilering. FinanceOS vraagt nooit je bankcodes en doet
            nooit betalingen of overschrijvingen.
          </p>
          <h2>Verwerkers</h2>
          <ul>
            <li>Mollie B.V. (betalingen).</li>
            <li>De mailprovider van de uitbater (verificatie- en herstelmails).</li>
            <li>Cloudflare (beveiligde verbinding naar de server), indien gebruikt.</li>
          </ul>
          <h2>Bewaartermijn en rechten</h2>
          <p>
            Je kunt je gegevens op elk moment exporteren en wissen via <em>Gegevens</em>. Na het
            opzeggen blijven ze bewaard (alleen-lezen) tot je ze wist. Back-ups worden versleuteld
            bewaard en na [termijn] verwijderd. Je hebt recht op inzage, verbetering, wissing,
            overdraagbaarheid en bezwaar, en kunt klacht indienen bij de
            Gegevensbeschermingsautoriteit.
          </p>
        </>
      ) : (
        <>
          <h1>Gebruiksvoorwaarden</h1>
          <p>
            Deze voorwaarden gelden voor het gebruik van FinanceOS aangeboden door {operator}{" "}
            (contact: {contact}).
          </p>
          <h2>De dienst</h2>
          <p>
            FinanceOS is een hulpmiddel om je eigen bankexports te analyseren. Het is geen
            financieel advies en geen bankdienst; saldi zijn laatst geïmporteerd, niet live.
            Berekeningen kunnen fouten bevatten: controleer belangrijke beslissingen.
          </p>
          <h2>Account en gezin</h2>
          <p>
            Je bent verantwoordelijk voor je wachtwoord en je tweestapsverificatie. De beheerder
            van een gezin beslist wie toegang krijgt. Deel je bankcodes nooit, ook niet met ons.
          </p>
          <h2>Abonnement</h2>
          <p>
            Na de proefperiode betaal je maandelijks vooraf via Mollie. Opzeggen kan altijd en
            geldt vanaf de volgende periode. Zonder betaling wordt je gezin na [7] dagen
            alleen-lezen; je gegevens worden niet automatisch gewist.
          </p>
          <h2>Aansprakelijkheid</h2>
          <p>[In te vullen met je adviseur.]</p>
        </>
      )}
      <p>
        <Link href="/">Terug</Link>
      </p>
    </article>
  );
}

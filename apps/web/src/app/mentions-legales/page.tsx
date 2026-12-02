import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Mentions légales — Adresse GN",
  description: "Éditeur, hébergement, propriété intellectuelle et sources de données du service Adresse GN.",
};

/**
 * Informations propres à l'éditeur. Un champ laissé vide n'est pas affiché : renseignez-les ici
 * (raison sociale, forme juridique, immatriculation, adresse, directeur de publication, hébergeur)
 * pour compléter la page sans autre modification.
 */
const LEGAL = {
  publisher: "Adresse GN",
  legalForm: "",
  registration: "",
  address: "Conakry, Guinée",
  email: "contact@adresse.gn",
  phone: "",
  publicationDirector: "",
  hosts: [] as { name: string; role: string; address?: string }[],
};

function Row({ label, value }: { label: string; value?: string }) {
  if (!value) return null;
  return (
    <p className="text-[15px] leading-relaxed text-slate-700">
      <span className="font-semibold text-slate-900">{label} :</span> {value}
    </p>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-10 first:mt-0">
      <h2 className="text-xl font-bold tracking-tight text-slate-950">{title}</h2>
      <div className="mt-3 space-y-3 text-[15px] leading-relaxed text-slate-700">{children}</div>
    </section>
  );
}

export default function Page() {
  return (
    <article>
      <section className="relative overflow-hidden bg-gradient-to-br from-slate-950 via-[#11284a] to-[#0B7F7E] px-4 py-16 sm:px-6 sm:py-20">
        <header className="relative mx-auto max-w-3xl text-center">
          <h1 className="text-3xl font-extrabold leading-tight tracking-tight text-white sm:text-4xl">Mentions légales</h1>
          <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-white/75">
            Qui édite Adresse GN, où le service est hébergé et d&apos;où viennent les données utilisées.
          </p>
        </header>
      </section>

      <div className="mx-auto max-w-3xl px-4 py-14 sm:px-6 sm:py-20">
        <Section title="Éditeur du service">
          <Row label="Service" value={LEGAL.publisher} />
          <Row label="Forme juridique" value={LEGAL.legalForm} />
          <Row label="Immatriculation" value={LEGAL.registration} />
          <Row label="Adresse" value={LEGAL.address} />
          <Row label="Directeur de la publication" value={LEGAL.publicationDirector} />
          <Row label="Courriel" value={LEGAL.email} />
          <Row label="Téléphone" value={LEGAL.phone} />
        </Section>

        {LEGAL.hosts.length > 0 && (
          <Section title="Hébergement">
            {LEGAL.hosts.map((host) => (
              <p key={host.name}>
                <span className="font-semibold text-slate-900">{host.name}</span> — {host.role}
                {host.address ? ` (${host.address})` : ""}
              </p>
            ))}
          </Section>
        )}

        <Section title="Propriété intellectuelle">
          <p>
            La marque, le logo, les textes, les interfaces et le code du service Adresse GN sont protégés. Toute
            reproduction ou réutilisation sans autorisation écrite de l&apos;éditeur est interdite, sauf pour les
            contenus que leurs auteurs ont expressément mis à disposition.
          </p>
        </Section>

        <Section title="Sources de données">
          <p>
            Les limites administratives (préfectures, sous-préfectures et communes) utilisées pour localiser les
            adresses proviennent de{" "}
            <a href="https://www.geoboundaries.org" target="_blank" rel="noopener noreferrer" className="font-medium text-[#0b5d8f] underline underline-offset-2">
              geoBoundaries
            </a>{" "}
            (jeu gbOpen), d&apos;après les données du Programme alimentaire mondial et du Bureau de la coordination des
            affaires humanitaires des Nations unies (OCHA), diffusées sous licence Creative Commons Attribution 3.0
            Organisations intergouvernementales (CC BY 3.0 IGO).
          </p>
          <p>
            Les positions des adresses elles-mêmes sont relevées sur place par les agents agréés d&apos;Adresse GN. Une
            position provisoire, estimée au centre de la commune ou de la préfecture, peut être affichée avant la pose
            de la balise ; elle est remplacée par la position mesurée.
          </p>
        </Section>

        <Section title="Responsabilité">
          <p>
            L&apos;éditeur s&apos;efforce de fournir des informations exactes et à jour, mais ne peut garantir
            l&apos;absence d&apos;erreur ni l&apos;exactitude permanente des positions, itinéraires et informations
            publiées par les établissements. Le service est fourni à titre d&apos;aide à la localisation : l&apos;utilisateur
            reste responsable de l&apos;usage qu&apos;il en fait.
          </p>
        </Section>

        <Section title="Données personnelles">
          <p>
            Le traitement de vos données personnelles est décrit dans notre{" "}
            <Link href="/confidentialite" className="font-medium text-[#0b5d8f] underline underline-offset-2">
              politique de confidentialité
            </Link>
            . Pour exercer vos droits ou poser une question, écrivez-nous à {LEGAL.email}.
          </p>
        </Section>
      </div>
    </article>
  );
}

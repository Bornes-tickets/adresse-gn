-- Conforts propres a chaque type de chambre + heures d'arrivee/depart de l'etablissement.
-- Additif uniquement.
--
-- Retour arriere :
--   ALTER TABLE public.establishment_offers DROP COLUMN IF EXISTS amenities;
--   ALTER TABLE public.establishments DROP COLUMN IF EXISTS check_in, DROP COLUMN IF EXISTS check_out;

ALTER TABLE public.establishment_offers
  ADD COLUMN IF NOT EXISTS amenities text[] NOT NULL DEFAULT '{}';

ALTER TABLE public.establishments
  ADD COLUMN IF NOT EXISTS check_in text,
  ADD COLUMN IF NOT EXISTS check_out text;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'establishments_check_times_check') THEN
    ALTER TABLE public.establishments
      ADD CONSTRAINT establishments_check_times_check CHECK (
        (check_in IS NULL OR check_in ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$')
        AND (check_out IS NULL OR check_out ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$')
      );
  END IF;
END $$;

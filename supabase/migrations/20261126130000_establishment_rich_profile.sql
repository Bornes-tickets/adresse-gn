-- Fiche enrichie d'un lieu : tarifs par type, avis, equipements, contacts, legendes de photos.
-- Additif uniquement : aucune colonne ni table existante n'est supprimee ou modifiee.
-- Acces uniquement par l'API Django (role postgres) : RLS active sans politique sur les nouvelles tables.
--
-- Retour arriere :
--   DROP TRIGGER IF EXISTS establishment_reviews_rating ON public.establishment_reviews;
--   DROP FUNCTION IF EXISTS public.trg_establishment_reviews_rating();
--   DROP FUNCTION IF EXISTS public.refresh_establishment_rating(uuid);
--   DROP TABLE IF EXISTS public.establishment_review_reports, public.establishment_reviews, public.establishment_offers;
--   ALTER TABLE public.establishment_photos DROP COLUMN IF EXISTS caption, DROP COLUMN IF EXISTS offer_id, DROP COLUMN IF EXISTS storage_path;
--   ALTER TABLE public.establishments DROP COLUMN IF EXISTS whatsapp, DROP COLUMN IF EXISTS email, DROP COLUMN IF EXISTS website,
--     DROP COLUMN IF EXISTS languages, DROP COLUMN IF EXISTS payment_methods, DROP COLUMN IF EXISTS amenities,
--     DROP COLUMN IF EXISTS price_range, DROP COLUMN IF EXISTS rating_avg, DROP COLUMN IF EXISTS rating_count;

-- 1. Champs de la fiche
ALTER TABLE public.establishments
  ADD COLUMN IF NOT EXISTS whatsapp text,
  ADD COLUMN IF NOT EXISTS email text,
  ADD COLUMN IF NOT EXISTS website text,
  ADD COLUMN IF NOT EXISTS languages text[] NOT NULL DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS payment_methods text[] NOT NULL DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS amenities text[] NOT NULL DEFAULT '{}',
  ADD COLUMN IF NOT EXISTS price_range smallint,
  ADD COLUMN IF NOT EXISTS rating_avg numeric(3,2),
  ADD COLUMN IF NOT EXISTS rating_count integer NOT NULL DEFAULT 0;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'establishments_price_range_check') THEN
    ALTER TABLE public.establishments
      ADD CONSTRAINT establishments_price_range_check CHECK (price_range IS NULL OR price_range BETWEEN 1 AND 4);
  END IF;
END $$;

-- 2. Tarifs par type (chambres, services)
CREATE TABLE IF NOT EXISTS public.establishment_offers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  establishment_id uuid NOT NULL REFERENCES public.establishments(id) ON DELETE CASCADE,
  kind text NOT NULL DEFAULT 'service' CHECK (kind IN ('room', 'service')),
  label text NOT NULL CHECK (char_length(label) BETWEEN 2 AND 120),
  description text CHECK (description IS NULL OR char_length(description) <= 500),
  price_amount bigint CHECK (price_amount IS NULL OR price_amount >= 0),
  price_unit text CHECK (price_unit IS NULL OR char_length(price_unit) <= 30),
  currency text NOT NULL DEFAULT 'GNF',
  capacity smallint CHECK (capacity IS NULL OR capacity BETWEEN 1 AND 50),
  sort_order integer NOT NULL DEFAULT 0,
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_establishment_offers_est ON public.establishment_offers (establishment_id, sort_order);

-- 3. Photos : legende, type de chambre associe, chemin de stockage
ALTER TABLE public.establishment_photos
  ADD COLUMN IF NOT EXISTS caption text,
  ADD COLUMN IF NOT EXISTS offer_id uuid REFERENCES public.establishment_offers(id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS storage_path text;

-- 4. Avis : une note par personne et par lieu
CREATE TABLE IF NOT EXISTS public.establishment_reviews (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  establishment_id uuid NOT NULL REFERENCES public.establishments(id) ON DELETE CASCADE,
  user_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  rating smallint NOT NULL CHECK (rating BETWEEN 1 AND 5),
  comment text CHECK (comment IS NULL OR char_length(comment) <= 1000),
  status text NOT NULL DEFAULT 'published' CHECK (status IN ('published', 'hidden')),
  hidden_reason text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (establishment_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_establishment_reviews_list ON public.establishment_reviews (establishment_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS public.establishment_review_reports (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  review_id uuid NOT NULL REFERENCES public.establishment_reviews(id) ON DELETE CASCADE,
  reporter_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  reason text CHECK (reason IS NULL OR char_length(reason) <= 500),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (review_id, reporter_id)
);

-- 5. Moyenne et nombre d'avis publies, tenus a jour automatiquement
CREATE OR REPLACE FUNCTION public.refresh_establishment_rating(p_establishment uuid)
RETURNS void LANGUAGE sql SET search_path = public AS $$
  UPDATE public.establishments e
  SET rating_count = s.c, rating_avg = s.a
  FROM (
    SELECT count(*)::int AS c, round(avg(rating)::numeric, 2) AS a
    FROM public.establishment_reviews
    WHERE establishment_id = p_establishment AND status = 'published'
  ) s
  WHERE e.id = p_establishment;
$$;

CREATE OR REPLACE FUNCTION public.trg_establishment_reviews_rating()
RETURNS trigger LANGUAGE plpgsql SET search_path = public AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    PERFORM public.refresh_establishment_rating(OLD.establishment_id);
    RETURN OLD;
  END IF;
  PERFORM public.refresh_establishment_rating(NEW.establishment_id);
  IF TG_OP = 'UPDATE' AND OLD.establishment_id <> NEW.establishment_id THEN
    PERFORM public.refresh_establishment_rating(OLD.establishment_id);
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS establishment_reviews_rating ON public.establishment_reviews;
CREATE TRIGGER establishment_reviews_rating
  AFTER INSERT OR UPDATE OR DELETE ON public.establishment_reviews
  FOR EACH ROW EXECUTE FUNCTION public.trg_establishment_reviews_rating();

-- 6. Securite : acces uniquement par l'API (RLS active, aucune politique, droits retires)
ALTER TABLE public.establishment_offers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.establishment_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.establishment_review_reports ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.establishment_offers, public.establishment_reviews, public.establishment_review_reports FROM anon, authenticated;

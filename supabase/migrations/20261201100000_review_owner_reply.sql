-- Reponse du proprietaire a un avis (forfaits avec la capacite review_reply). Additif uniquement.
--
-- Retour arriere :
--   ALTER TABLE public.establishment_reviews DROP COLUMN IF EXISTS owner_reply, DROP COLUMN IF EXISTS owner_reply_at;

ALTER TABLE public.establishment_reviews
  ADD COLUMN IF NOT EXISTS owner_reply text,
  ADD COLUMN IF NOT EXISTS owner_reply_at timestamptz;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'establishment_reviews_owner_reply_len') THEN
    ALTER TABLE public.establishment_reviews
      ADD CONSTRAINT establishment_reviews_owner_reply_len CHECK (owner_reply IS NULL OR char_length(owner_reply) BETWEEN 1 AND 1000);
  END IF;
END $$;

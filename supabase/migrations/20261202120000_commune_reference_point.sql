-- Position de repli (provisoire) pour les communes sans contour : centre de leur prefecture historique.
-- Additif uniquement. Utilisee seulement quand ni contour ni adresse localisee n'existent ; l'agent fixe la position reelle a la pose.
--
-- Retour arriere :
--   ALTER TABLE public.communes DROP COLUMN IF EXISTS reference_point, DROP COLUMN IF EXISTS reference_source;

ALTER TABLE public.communes
  ADD COLUMN IF NOT EXISTS reference_point geography(Point, 4326),
  ADD COLUMN IF NOT EXISTS reference_source text;

-- Contrôle de cohérence de la position posée par l'agent (indicatif, non bloquant).
ALTER TABLE public.addresses
  ADD COLUMN IF NOT EXISTS position_check text,
  ADD COLUMN IF NOT EXISTS position_check_distance_m integer;

COMMENT ON COLUMN public.addresses.position_check IS
  'ok | near | outside | unknown : position posée par rapport au contour (ou point de référence) de la commune.';
COMMENT ON COLUMN public.addresses.position_check_distance_m IS
  'Distance en mètres au contour ou au point de référence de la commune (0 si dans le contour).';

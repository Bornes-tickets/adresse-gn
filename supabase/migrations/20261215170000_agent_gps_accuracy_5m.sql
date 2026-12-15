-- ================================================================================================
-- AGENT GPS : tolerance de precision portee de 3.0 m a 5.0 m (mesures brutes Agent V1)
--
--   * Les lignes existantes ne sont pas modifiees (elles respectent deja <= 3.0 m, donc <= 5.0 m).
--   * Seule la borne haute de la contrainte change ; les autres gardes restent identiques.
-- ================================================================================================

ALTER TABLE public.installation_measures
DROP CONSTRAINT IF EXISTS installation_measures_agent_v1_payload_check;

ALTER TABLE public.installation_measures
ADD CONSTRAINT installation_measures_agent_v1_payload_check
CHECK (
    sequence_no IS NULL
    OR (
        installation_id IS NOT NULL

        AND lat IS NOT NULL
        AND lat BETWEEN -90 AND 90

        AND lng IS NOT NULL
        AND lng BETWEEN -180 AND 180

        AND accuracy_m IS NOT NULL
        AND accuracy_m >= 0
        AND accuracy_m <= 5.0

        AND taken_at IS NOT NULL
    )
);

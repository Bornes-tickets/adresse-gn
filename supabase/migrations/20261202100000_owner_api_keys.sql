-- Acces API (forfait Multi-sites) : cles personnelles du proprietaire, lecture seule. Additif uniquement.
-- Seule l'empreinte SHA-256 de la cle est stockee ; la cle complete n'est montree qu'une fois.
--
-- Retour arriere :
--   ALTER TABLE public.api_keys DROP COLUMN IF EXISTS owner_id, DROP COLUMN IF EXISTS name,
--     DROP COLUMN IF EXISTS key_prefix, DROP COLUMN IF EXISTS last_used_at, DROP COLUMN IF EXISTS revoked_at;

CREATE TABLE IF NOT EXISTS public.api_keys (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id UUID REFERENCES public.organizations(id) ON DELETE CASCADE,
  key_hash TEXT NOT NULL,
  scopes TEXT[] DEFAULT ARRAY['read']::TEXT[],
  quota_month INT DEFAULT 10000,
  active BOOLEAN DEFAULT true,
  created_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.api_usage (
  id BIGSERIAL PRIMARY KEY,
  key_id UUID REFERENCES public.api_keys(id) ON DELETE CASCADE,
  endpoint TEXT,
  ts TIMESTAMPTZ DEFAULT now(),
  response_code INT
);

ALTER TABLE public.api_keys
  ADD COLUMN IF NOT EXISTS owner_id uuid REFERENCES public.profiles(id) ON DELETE CASCADE,
  ADD COLUMN IF NOT EXISTS name text,
  ADD COLUMN IF NOT EXISTS key_prefix text,
  ADD COLUMN IF NOT EXISTS last_used_at timestamptz,
  ADD COLUMN IF NOT EXISTS revoked_at timestamptz;

CREATE UNIQUE INDEX IF NOT EXISTS api_keys_key_hash_uidx ON public.api_keys (key_hash);
CREATE INDEX IF NOT EXISTS api_keys_owner_idx ON public.api_keys (owner_id) WHERE owner_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS api_usage_key_ts_idx ON public.api_usage (key_id, ts);

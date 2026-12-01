-- Comptes d'equipe : un proprietaire (forfait avec team_accounts) donne a d'autres comptes
-- la gestion de la fiche de ses lieux (infos, tarifs, photos, reponses aux avis). Additif uniquement.
--
-- Retour arriere : DROP TABLE IF EXISTS public.owner_team_members;

CREATE TABLE IF NOT EXISTS public.owner_team_members (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  owner_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  member_id uuid NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  role text NOT NULL DEFAULT 'manager' CHECK (role IN ('manager')),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active')),
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT owner_team_members_not_self CHECK (owner_id <> member_id),
  UNIQUE (owner_id, member_id)
);
CREATE INDEX IF NOT EXISTS owner_team_members_member_idx ON public.owner_team_members (member_id);
ALTER TABLE public.owner_team_members ENABLE ROW LEVEL SECURITY;

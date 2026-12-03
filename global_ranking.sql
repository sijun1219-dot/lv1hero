-- Supabase SQL Editor에서 배포 전 한 번 실행. players.state는 기존 게임의 JSON 데이터.
create or replace function public.hero_standing(member_key text)
returns table ("position" bigint, population bigint, hero jsonb)
language sql stable security invoker set search_path = public
as $$
  select ranked.place, ranked.total, ranked.data
  from (
    select user_id, state::jsonb as data,
           row_number() over (order by (state->>'power')::integer desc, user_id collate "C") as place,
           count(*) over () as total
    from public.players
    where user_id like 'hero:%'
  ) ranked
  where ranked.user_id = member_key;
$$;
revoke all on function public.hero_standing(text) from public, anon, authenticated;
grant execute on function public.hero_standing(text) to service_role;

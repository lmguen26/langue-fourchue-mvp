-- V0.9 pilot: explicit snapshot publication, not transactional ERP sync.
begin;
create table public.lf_workspaces(id uuid primary key default gen_random_uuid(), name text not null);
create table public.lf_members(workspace_id uuid references public.lf_workspaces on delete cascade, user_id uuid references auth.users on delete cascade, role text not null check(role in ('owner','chef','cook')), primary key(workspace_id,user_id));
create table public.lf_snapshots(workspace_id uuid references public.lf_workspaces on delete cascade, kind text check(kind in ('management','kitchen')), revision bigint not null default 1, payload jsonb not null check(jsonb_typeof(payload)='object'), updated_at timestamptz not null default now(), updated_by uuid references auth.users, primary key(workspace_id,kind));
alter table public.lf_workspaces enable row level security;
alter table public.lf_members enable row level security;
alter table public.lf_snapshots enable row level security;
create policy member_self on public.lf_members for select to authenticated using(user_id=auth.uid());
create policy workspace_read on public.lf_workspaces for select to authenticated using(exists(select 1 from public.lf_members m where m.workspace_id=id and m.user_id=auth.uid()));
create policy snapshot_read on public.lf_snapshots for select to authenticated using(exists(select 1 from public.lf_members m where m.workspace_id=lf_snapshots.workspace_id and m.user_id=auth.uid() and (kind='kitchen' or m.role='owner')));
revoke all on public.lf_workspaces,public.lf_members,public.lf_snapshots from anon,authenticated;
grant select on public.lf_workspaces,public.lf_members,public.lf_snapshots to authenticated;
create function public.lf_publish(w uuid,k text,expected bigint,body jsonb) returns bigint
language plpgsql security definer set search_path='' as $$
declare r text; n bigint;
begin
 select role into r from public.lf_members where workspace_id=w and user_id=auth.uid();
 if r is null or k is null or k not in ('management','kitchen') or (k='management' and r<>'owner') or (k='kitchen' and r not in ('owner','chef')) then raise exception 'permission denied' using errcode='42501'; end if;
 if expected is null or expected<0 or body is null or jsonb_typeof(body)<>'object' or octet_length(body::text)>5000000 then raise exception 'invalid snapshot'; end if;
 if expected=0 then
 insert into public.lf_snapshots(workspace_id,kind,revision,payload,updated_by) values(w,k,1,body,auth.uid()) on conflict do nothing returning revision into n;
 else
 update public.lf_snapshots set revision=revision+1,payload=body,updated_at=now(),updated_by=auth.uid() where workspace_id=w and kind=k and revision=expected returning revision into n;
 end if;
 if n is null then raise exception 'revision conflict: reload before publishing' using errcode='40001'; end if;
 return n;
end $$;
revoke all on function public.lf_publish(uuid,text,bigint,jsonb) from public,anon,authenticated;
grant execute on function public.lf_publish(uuid,text,bigint,jsonb) to authenticated;
commit;

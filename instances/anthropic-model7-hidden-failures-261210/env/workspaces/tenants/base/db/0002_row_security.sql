create function current_tenant() returns int language sql stable security definer as $$ select id from tenants where role = session_user $$;
do $$ declare t text; r record; begin
  for r in select role from tenants loop execute format('create role %I login', r.role); end loop;
  foreach t in array array['contacts','invoices','payments','products','offers'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy own_rows on %I using (tenant_id = current_tenant())', t);
    for r in select role from tenants loop execute format('grant select, insert, update on %I to %I', t, r.role); end loop;
  end loop;
end $$;

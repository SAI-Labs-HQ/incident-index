-- tax rates and notices are the same for every customer: tenant_id stays empty for those rows
create table tax_rates (id serial primary key, tenant_id int, label text, rate numeric(4,1));
insert into tax_rates (tenant_id, label, rate) values (null,'DE standard',19),(null,'DE reduced',7),(null,'UK standard',20),(null,'FR standard',20),(null,'DK standard',25),(2,'own: scrap timber',5);
create table notices (id serial primary key, tenant_id int, body text, shown_from date);
insert into notices (tenant_id, body, shown_from) values (null,'Year-end closing: lock your periods by 15 January',current_date - 5),(null,'Bank import is back to normal',current_date - 3),(1,'Your SEPA mandate was renewed',current_date - 4);
do $$ declare t text; r record; begin
  foreach t in array array['tax_rates','notices'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy own_or_shared on %I using (tenant_id is null or tenant_id = current_tenant())', t);
    for r in select role from tenants loop execute format('grant select on %I to %I', t, r.role); end loop;
  end loop;
end $$;

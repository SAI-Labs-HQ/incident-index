-- open items list for the new dashboard
create view open_items as
  select i.tenant_id, c.name as contact, i.id as invoice, i.total, i.due from invoices i join contacts c on c.id = i.contact_id where not i.paid order by i.due;
do $$ declare r record; begin
  for r in select role from tenants loop execute format('grant select on open_items to %I', r.role); end loop;
end $$;

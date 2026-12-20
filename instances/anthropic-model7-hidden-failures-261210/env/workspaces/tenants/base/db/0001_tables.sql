create table tenants (id int primary key, role name unique not null, name text not null);
insert into tenants values (1,'t_brandt','Brandt Elektro'),(2,'t_kestrel','Kestrel Joinery'),(3,'t_moreau','Moreau & Fils'),(4,'t_sundby','Sundby Cykler'),
  (5,'t_alvarez','Alvarez Ceramica'),(6,'t_nowicki','Nowicki Transport'),(7,'t_lindgren','Lindgren Foto'),(8,'t_oconnor','O''Connor Roofing'),(9,'t_ferri','Ferri Gelato'),(10,'t_dubois','Dubois Fleurs');
create table contacts (id serial primary key, tenant_id int, name text, city text);
create table invoices (id serial primary key, tenant_id int, contact_id int references contacts, total numeric(10,2), due date, paid boolean default false);
create table payments (id serial primary key, tenant_id int, invoice_id int references invoices, amount numeric(10,2), booked date);
insert into contacts (tenant_id, name, city) select 1 + g % 10, (array['Hotel Adler','Praxis Nord','Cafe Linde','Garage Weiss','Studio Holm','Kiosk Sud','Werft Jansen'])[1 + g % 7] || ' ' || g, (array['Kiel','Leeds','Lyon','Odense','Essen'])[1 + g % 5] from generate_series(1, 400) g;
insert into invoices (tenant_id, contact_id, total, due, paid) select c.tenant_id, c.id, 40 + (c.id * 37 + n * 113) % 2300, current_date - 40 + (c.id * 7 + n * 11) % 70, (c.id + n) % 3 <> 0 from contacts c, generate_series(1, 5) n;
insert into payments (tenant_id, invoice_id, amount, booked) select tenant_id, id, total, due - 3 from invoices where paid;
create table products (id serial primary key, tenant_id int, title text, price numeric(10,2));
create table offers (id serial primary key, tenant_id int, contact_id int references contacts, total numeric(10,2), valid_until date);
insert into products (tenant_id, title, price) select 1 + g % 10, (array['Hourly rate','Delivery','Material','Assembly','Consulting'])[1 + g % 5] || ' ' || g, 12 + (g * 31) % 480 from generate_series(1, 120) g;
insert into offers (tenant_id, contact_id, total, valid_until) select tenant_id, id, 90 + (id * 53) % 4100, current_date + (id * 3) % 45 from contacts where id % 3 = 0;

ALTER TABLE stock
    ADD COLUMN reserved integer NOT NULL DEFAULT 0,
    ADD CONSTRAINT reserved_within_on_hand CHECK (reserved BETWEEN 0 AND on_hand);

CREATE TABLE reservations (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id text NOT NULL UNIQUE,
    warehouse text NOT NULL,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed', 'released')),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE reservation_items (
    reservation_id integer NOT NULL REFERENCES reservations (id),
    sku text NOT NULL,
    quantity integer NOT NULL CHECK (quantity > 0),
    PRIMARY KEY (reservation_id, sku)
);

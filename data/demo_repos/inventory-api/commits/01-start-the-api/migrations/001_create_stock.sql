CREATE TABLE stock (
    sku text NOT NULL,
    warehouse text NOT NULL,
    on_hand integer NOT NULL CHECK (on_hand >= 0),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (sku, warehouse)
);

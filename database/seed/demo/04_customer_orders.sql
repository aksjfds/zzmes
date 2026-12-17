-- 开发库订单快照，账户按用户名查找，明细主键由数据库生成。
INSERT INTO customer_order (
    no, customer_code, order_date, delivery_date, created_by, created_at, revision, status
) VALUES (
    'order01', 'CUS-01', DATE '2026-12-01', DATE '2027-01-01',
    (SELECT id FROM users WHERE username = 'business-supervisor'),
    TIMESTAMPTZ '2026-12-16 01:39:36.879503+00', 3, 'published'
);

INSERT INTO customer_order_item (order_no, customer_product_code, quantity)
VALUES ('order01', 'CHG3H88F730', 2000);

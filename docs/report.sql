-- Управленческий отчёт по продажам за период.
-- Параметры: :date_from и :date_to в формате YYYY-MM-DD.
WITH sale_cost AS (
    SELECT sale_id, SUM(quantity * unit_cost) AS cogs
    FROM fifo_allocations
    GROUP BY sale_id
), sale_finance AS (
    SELECT
        s.id,
        s.date,
        p.name AS product,
        m.name AS marketplace,
        s.quantity,
        s.unit_price,
        s.quantity * s.unit_price AS revenue,
        COALESCE(sc.cogs, 0) AS cogs,
        COALESCE(e.commission, 0) AS commission,
        COALESCE(e.logistics, 0) AS logistics,
        COALESCE(e.advertising, 0) AS advertising
    FROM sales s
    JOIN products p ON p.id = s.product_id
    JOIN marketplaces m ON m.id = s.marketplace_id
    LEFT JOIN sale_cost sc ON sc.sale_id = s.id
    LEFT JOIN sale_expenses e ON e.sale_id = s.id
    WHERE s.date BETWEEN :date_from AND :date_to
)
SELECT
    product,
    marketplace,
    SUM(quantity) AS units_sold,
    SUM(revenue) AS revenue,
    SUM(cogs) AS cogs,
    SUM(commission + logistics + advertising) AS marketplace_expenses,
    SUM(revenue - cogs - commission - logistics - advertising) AS contribution_profit,
    ROUND(100.0 * SUM(revenue - cogs - commission - logistics - advertising) / NULLIF(SUM(revenue), 0), 1) AS margin_percent
FROM sale_finance
GROUP BY product, marketplace
ORDER BY contribution_profit DESC;

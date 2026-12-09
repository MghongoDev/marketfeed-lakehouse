-- A trade in silver must come from one pull. The same request window landed
-- on two days is two pulls; counting both would double every trade.
select
    natural_key,
    count(distinct pull_id) as pulls
from {{ ref('stg_insider_transactions') }}
group by natural_key
having count(distinct pull_id) > 1

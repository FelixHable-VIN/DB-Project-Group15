# Database Performance Evaluation

## Dataset

- Surgeries: 50,000
- Patients: 15,070
- Surgical team assignments: 250,000
- Implant items: 71,451
- Follow-ups: 94,001
- Audit records: 120,574
- Recalls: 4

## Methodology

- Database: implant_tracking_perf
- Identical queries and datasets before and after indexing.
- Optimizer statistics refreshed using ANALYZE TABLE.
- One warm-up execution and three measured executions.
- Median execution times obtained from EXPLAIN ANALYZE.

## Benchmark results

| Query | Before (ms) | After (ms) | Reduction | Speedup |
|---|---:|---:|---:|---:|
| Surgery statistics | 1.710 | 0.187 | 89.06% | 9.14x |
| Severe complications | 44.900 | 0.330 | 99.27% | 136.06x |
| Recall follow-ups | 9.352 | 7.323 | 21.70% | 1.28x |
| Audit history | 851.000 | 0.447 | 99.95% | 1903.80x |

Q3 uses estimated combined iterator timings, calculated
from the main join time and dependent subquery timings.

## Execution plan improvements

- Q1: Index records processed reduced from 600 to 114.
- Q2: Full table scan replaced by a covering index scan,
  reducing scanned records from 94,001 to 385.
- Q3: Covering index lookup reduced follow-up retrieval
  time, although repeated sorting remained.
- Q4: Separate sorting eliminated, and index records
  retrieved reduced from 70,832 to 100.

## Limitations

Results are workload-specific and obtained on a synthetic
dataset. Additional indexes increase storage requirements
and maintenance costs during write operations.
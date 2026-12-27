"""Offline comparison only. Each CSV row is an independent steady test run."""
import argparse
import csv
import math
import statistics


def compare(rows):
    runs = []
    ids = set()
    for row in rows:
        run = row['run_id']
        if not run or run in ids or row['group'] not in ('reference','clean','restricted'):
            raise ValueError('Require unique run IDs and reference, clean or restricted groups')
        ids.add(run)
        q, dp = float(row['airflow_l_s']), float(row['filter_pa'])
        if not all(math.isfinite(x) and x > 0 for x in (q, dp)):
            raise ValueError('Require positive finite independent airflow and pressure')
        runs.append((row['group'], q, dp))
    ref = [(q,p) for group,q,p in runs if group == 'reference']
    if len(set(q for q,_ in ref)) < 3:
        raise ValueError('Need at least three distinct clean reference flows')
    slope, intercept = statistics.linear_regression(
        [math.log(q) for q,_ in ref], [math.log(p) for _,p in ref])
    if not 0 < slope <= 3:
        raise ValueError('Check the reference measurements and flow model')
    low, high = min(q for q,_ in ref), max(q for q,_ in ref)
    fixed = statistics.median(p for _,p in ref)
    counts = {method: dict(TP=0, FP=0, TN=0, FN=0) for method in ('fixed','flow_adjusted')}
    outside = 0
    for group,q,p in runs:
        if group == 'reference':
            continue
        if not low <= q <= high:
            outside += 1
            continue
        predicted = math.exp(intercept + slope * math.log(q))
        for method, base in [('fixed', fixed), ('flow_adjusted', predicted)]:
            positive = p/base > 1.40
            correct = positive == (group == 'restricted')
            counts[method][('T' if correct else 'F') + ('P' if positive else 'N')] += 1
    return dict(exponent=slope, outside_range=outside, counts=counts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv_file')
    with open(parser.parse_args().csv_file, newline='', encoding='utf-8-sig') as source:
        print(compare(csv.DictReader(source)))

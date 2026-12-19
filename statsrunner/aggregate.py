import copy
import datetime
import decimal
import inspect
import json
import os
import sys
import traceback
from collections import defaultdict

import statsrunner
from statsrunner import common


def decimal_default(obj):
    if hasattr(obj, "value"):
        if type(obj.value) == datetime.datetime:
            return obj.value.strftime("%Y-%m-%d %H:%M:%S %z")
        else:
            return obj.value
    else:
        return common.decimal_default(obj)


def dict_sum_inplace(d1, d2):
    """Merge values from dictionary d2 into d1."""
    if d1 is None:
        return
    for k, v in d2.items():
        if type(v) == dict or type(v) == defaultdict:
            if k in d1:
                dict_sum_inplace(d1[k], v)
            else:
                d1[k] = copy.deepcopy(v)
        elif type(d1) != defaultdict and k not in d1:
            d1[k] = copy.deepcopy(v)
        # Can we do a more robust approach?
        # Dashboard checks type is in [int, decimal.Decimal, float]
        # https://github.com/IATI/IATI-Stats/blob/master/statsrunner/aggregate.py#L22-L42
        elif d1[k] is None or v is None:
            continue
        else:
            d1[k] += v


def make_blank(stats_module):
    """Return dictionary of stats functions for enabled stats_modules."""
    blank = {}
    for stats_object in [
        stats_module.ActivityStats(),
        stats_module.ActivityFileStats(),
        stats_module.OrganisationStats(),
        stats_module.OrganisationFileStats(),
        stats_module.PublisherStats(),
        stats_module.AllDataStats(),
    ]:
        stats_object.blank = True
        for name, function in inspect.getmembers(stats_object, predicate=inspect.ismethod):
            if not statsrunner.shared.use_stat(stats_object, name):
                continue
            blank[name] = function()
    return blank


def aggregate_file(stats_module, stats_json, output_dir):
    """Create JSON file for each stats_module function."""
    subtotal = make_blank(stats_module)  # FIXME This may be inefficient
    for activity_json in stats_json["elements"]:
        dict_sum_inplace(subtotal, activity_json)
    dict_sum_inplace(subtotal, stats_json["file"])

    try:
        os.makedirs(output_dir)
    except OSError:
        pass
    for aggregate_name, aggregate in subtotal.items():
        with open(os.path.join(output_dir, aggregate_name + ".json"), "w") as fp:
            json.dump(common.sort_keys(aggregate), fp, indent=2, default=decimal_default)

    return subtotal


def aggregate(args):
    import importlib

    stats_module = importlib.import_module(args.stats_module)

    for newdir in ["aggregated-publisher", "aggregated-file", "aggregated"]:
        try:
            os.mkdir(os.path.join(args.output, newdir))
        except OSError:
            pass

    blank = make_blank(stats_module)

    if args.verbose_loop:
        base_folder = os.path.join(args.output, "loop")
    else:
        base_folder = os.path.join(args.output, "aggregated-file")
    total = copy.deepcopy(blank)
    folders = os.listdir(base_folder)

    datasets_by_reporting_org = defaultdict(list)
    if args.reporting_orgs_metadata:
        with open(args.reporting_orgs_metadata) as fp:
            reporting_orgs_metadata = json.load(fp)
            # Add missing reporting orgs by looking the metadata file
            # This happens if the bulk data service has excluded all datasets for this reporting org
            reporting_org_short_names = {ro["short_name"] for ro in reporting_orgs_metadata.get("reporting_orgs")}
            reporting_orgs_by_short_name = {
                ro["short_name"]: ro for ro in reporting_orgs_metadata.get("reporting_orgs")
            }
            folders = sorted(list(set(folders) | reporting_org_short_names))
        dataset_metadata_path = os.path.join(os.path.dirname(args.reporting_orgs_metadata), "datasets-full.json")
        if os.path.exists(dataset_metadata_path):
            with open(dataset_metadata_path) as fp:
                datasets_metadata = json.load(fp)
                for dataset in datasets_metadata.get("datasets", []):
                    if "reporting_org_short_name" in dataset:
                        datasets_by_reporting_org[dataset["reporting_org_short_name"]].append(dataset)
    else:
        reporting_orgs_by_short_name = {}

    for folder in folders:
        publisher_total = copy.deepcopy(blank)
        try:
            jsonfilefolders = os.listdir(os.path.join(base_folder, folder))
        except FileNotFoundError:
            jsonfilefolders = []

        for jsonfilefolder in jsonfilefolders:
            if args.verbose_loop:
                with open(os.path.join(base_folder, folder, jsonfilefolder)) as jsonfp:
                    stats_json = json.load(jsonfp, parse_float=decimal.Decimal)
                    subtotal = aggregate_file(
                        stats_module, stats_json, os.path.join(args.output, "aggregated-file", folder, jsonfilefolder)
                    )
            else:
                subtotal = copy.deepcopy(blank)
                for jsonfile in os.listdir(os.path.join(base_folder, folder, jsonfilefolder)):
                    with open(os.path.join(base_folder, folder, jsonfilefolder, jsonfile)) as jsonfp:
                        stats_json = json.load(jsonfp, parse_float=decimal.Decimal)
                        subtotal[jsonfile[:-5]] = stats_json

            dict_sum_inplace(publisher_total, subtotal)

        publisher_stats = stats_module.PublisherStats()
        publisher_stats.aggregated = publisher_total
        publisher_stats.folder = folder
        publisher_stats.today = args.today
        # Reporting Org (publisher) level metadata
        publisher_stats.metadata = reporting_orgs_by_short_name.get(folder)
        # Dataset level metadata for all the datasets this Reporting Org publishes
        publisher_stats.datasets = datasets_by_reporting_org.get(folder)
        for name, function in inspect.getmembers(publisher_stats, predicate=inspect.ismethod):
            if not statsrunner.shared.use_stat(publisher_stats, name):
                continue
            try:
                publisher_total[name] = function()
            except KeyboardInterrupt:
                exit()
            except Exception:
                traceback.print_exc(file=sys.stdout)

        dict_sum_inplace(total, publisher_total)
        for aggregate_name, aggregate in publisher_total.items():
            try:
                os.mkdir(os.path.join(args.output, "aggregated-publisher", folder))
            except OSError:
                pass
            aggregated_publisher_filename = os.path.join(args.output, "aggregated-publisher", folder, aggregate_name + ".json")
            with open(aggregated_publisher_filename, "w") as fp:
                json.dump(common.sort_keys(aggregate), fp, indent=2, default=decimal_default)

    all_stats = stats_module.AllDataStats()
    all_stats.aggregated = total
    for name, function in inspect.getmembers(all_stats, predicate=inspect.ismethod):
        if not statsrunner.shared.use_stat(all_stats, name):
            continue
        total[name] = function()

    for aggregate_name, aggregate in total.items():
        with open(os.path.join(args.output, "aggregated", aggregate_name + ".json"), "w") as fp:
            json.dump(common.sort_keys(aggregate), fp, indent=2, default=decimal_default)

    for aggregate_name, aggregate in total.items():
        if aggregate_name.startswith("traceable_"):
            for publisher in aggregate:
                filename = os.path.join(args.output, "aggregated-publisher", publisher, aggregate_name + ".json")
                value = aggregate[publisher]
                with open(filename, "w") as fp:
                    json.dump(value, fp, indent=2, default=decimal_default)


GITOUT_DIR = os.environ.get("GITOUT_DIR") or "gitout"


def aggregate_publisher_with_history(args):
    import importlib

    stats_module = importlib.import_module(args.stats_module)
    blank = make_blank(stats_module)

    base_folder = os.path.join(args.output, "aggregated-publisher")
    folders = os.listdir(base_folder)
    for folder in folders:
        publisher_total = copy.deepcopy(blank)
        for jsonfile in os.listdir(os.path.join(base_folder, folder)):
            with open(os.path.join(base_folder, folder, jsonfile)) as jsonfp:
                stats_json = json.load(jsonfp, parse_float=decimal.Decimal)
                publisher_total[jsonfile[:-5]] = stats_json

        publisher = folder
        gitout_publisher_total = {}
        gitout_publisher_folder = os.path.join(GITOUT_DIR, "gitaggregate-publisher-dated", publisher)
        for jsonfile in os.listdir(gitout_publisher_folder):
            with open(os.path.join(gitout_publisher_folder, jsonfile)) as jsonfp:
                stats_json = json.load(jsonfp, parse_float=decimal.Decimal)
                gitout_publisher_total[jsonfile[:-5]] = stats_json

        publisher_stats = stats_module.PublisherWithHistoryStats()
        publisher_stats.aggregated = publisher_total
        publisher_stats.gitaggregated = gitout_publisher_total
        publisher_stats.folder = folder
        publisher_stats.today = args.today
        publisher_over_time_total = {}
        for name, function in inspect.getmembers(publisher_stats, predicate=inspect.ismethod):
            if not statsrunner.shared.use_stat(publisher_stats, name):
                continue
            try:
                publisher_over_time_total[name] = function()
            except KeyboardInterrupt:
                exit()
            except Exception:
                traceback.print_exc(file=sys.stdout)

        for aggregate_name, aggregate in publisher_over_time_total.items():
            try:
                os.mkdir(os.path.join(args.output, "aggregated-publisher", folder))
            except OSError:
                pass
            with open(os.path.join(args.output, "aggregated-publisher", folder, aggregate_name + ".json"), "w") as fp:
                json.dump(common.sort_keys(aggregate), fp, indent=2, default=decimal_default)

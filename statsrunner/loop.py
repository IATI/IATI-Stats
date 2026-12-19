import inspect
import json
import os
import sys
import traceback

from collections import defaultdict
from lxml import etree

import statsrunner.aggregate
import statsrunner.shared
from statsrunner.common import decimal_default, sort_keys


def call_stats(this_stats, args):
    """Create dictionary of enabled stats for this_stats object.

    Args:
      this_stats (cls): stats_module that specifies calculations for relevant input, processed by internal methods of process_file().

      args: Object containing program run options (set by CLI arguments at runtime. See __init__ for more details).
    """
    this_out = {}
    # For each method within this_stats object check the method is an enabled stat, if it is not enabled continue to next method.
    for name, function in inspect.getmembers(this_stats, predicate=inspect.ismethod):
        # If method is an enabled stat, add the method to the this_out dictionary, unless the exception criteria are met.
        if not statsrunner.shared.use_stat(this_stats, name):
            continue
        try:
            this_out[name] = function()
        except KeyboardInterrupt:
            exit()
        except Exception:
            traceback.print_exc(file=sys.stdout)
    if args.debug:
        print(this_out)
    return this_out


def process_file(*args):
    """Create output file path or write output file."""
    args = args[0]
    inputfile = args[0]
    output_dir = args[1]
    folder = args[2]
    xmlfile = args[3]
    args = args[4]
    import importlib

    # Python module to import stats from defaults to stats.dashboard
    stats_module = importlib.import_module(args.stats_module)
    # When args.verbose_loop is true, create directory and set outputfile according to loop path.
    if args.verbose_loop:
        try:
            os.makedirs(os.path.join(output_dir, "loop", folder))
        except OSError:
            pass
        outputfile = os.path.join(output_dir, "loop", folder, xmlfile.removesuffix(".xml"))
    # If args.verbose_loop is false, set outputfile according to aggregated-file path.
    else:
        outputfile = os.path.join(output_dir, "aggregated-file", folder, xmlfile.removesuffix(".xml"))

    # If default args is set to only create new files, check for existing file and return early.
    if args.new:
        if os.path.exists(outputfile):
            return
    # If default args are not set to only create new files try setting file_size to size of file in bytes.
    try:
        file_size = os.stat(inputfile).st_size
        # If the file size is greater than the registry limit, set stats_json file value to 'too large'.
        # Registry limit: https://github.com/IATI/ckanext-iati/blob/6ec9109826aec42e4fc9297db198753f83a48f80/ckanext/iati/archiver.py#L34-L36
        if file_size > 60000000:
            stats_json = {"file": {"toolarge": 1, "file_size": file_size}, "elements": []}
        # If file size is within limit, set doc to the value of the complete inputfile document, and set root to the root of element tree for doc.
        else:
            doc = etree.parse(inputfile)
            root = doc.getroot()

            def process_stats_file(FileStats):
                """Set object elements and pass to call_stats()."""
                file_stats = FileStats()
                file_stats.doc = doc
                file_stats.root = root
                file_stats.strict = args.strict
                file_stats.context = "in " + inputfile
                file_stats.fname = os.path.basename(inputfile)
                file_stats.inputfile = inputfile
                return call_stats(file_stats, args)

            def process_stats_element(ElementStats, tagname=None):
                """Generate object elements and yield to call_stats()."""
                for element in root:
                    if tagname and tagname != element.tag:
                        continue
                    element_stats = ElementStats()
                    element_stats.element = element
                    element_stats.strict = args.strict
                    element_stats.context = "in " + inputfile
                    element_stats.today = args.today
                    element_stats.folder = folder
                    previous_pass_aggregated_publisher = defaultdict(dict)
                    out_aggregated_publisher_folder = os.path.join(output_dir, "aggregated-publisher", folder)
                    if os.path.exists(out_aggregated_publisher_folder):
                        for jsonfile in os.listdir(out_aggregated_publisher_folder):
                            with open(os.path.join(out_aggregated_publisher_folder, jsonfile)) as fp:
                                previous_pass_aggregated_publisher[jsonfile.removesuffix(".json")] = json.load(fp)
                    element_stats.previous_pass_aggregated_publisher = previous_pass_aggregated_publisher
                    yield call_stats(element_stats, args)

            def process_stats(FileStats, ElementStats, tagname=None):
                """Create dictionary with processed stats_module objects.

                Args:
                    FileStats (cls): stats_module that contains calculations for an organisation or activity XML file.
                    ElementStats (cls): stats_module that contains raw stats calculations for a single organisation or activity.
                    tagname: Label for type of stats_module.

                Returns:
                    Dictionary with values that are dictionaries of the enabled stats for the file and elements being processed.
                """
                file_out = process_stats_file(FileStats)
                out = process_stats_element(ElementStats, tagname)
                return {"file": file_out, "elements": out}

            if root.tag == "iati-activities":
                stats_json = process_stats(stats_module.ActivityFileStats, stats_module.ActivityStats, "iati-activity")
            elif root.tag == "iati-organisations":
                stats_json = process_stats(
                    stats_module.OrganisationFileStats, stats_module.OrganisationStats, "iati-organisation"
                )
            else:
                stats_json = {"file": {"nonstandardroots": 1}, "elements": []}

    # If there is a ParseError print statement, then set stats_json file value according to whether the file size is zero.
    except etree.ParseError:
        print("Could not parse file {0}".format(inputfile))
        if os.path.getsize(inputfile) == 0:
            # Assume empty files are download errors, not invalid XML
            stats_json = {"file": {"emptyfile": 1}, "elements": []}
        else:
            stats_json = {"file": {"invalidxml": 1}, "elements": []}

    # If args.verbose_loop is true, assign value of list of stats_json element keys to stats_json elements key and write to json file.
    if args.verbose_loop:
        with open(outputfile, "w") as outfp:
            stats_json["elements"] = list(stats_json["elements"])
            json.dump(sort_keys(stats_json), outfp, indent=2, default=decimal_default)
    # If args.verbose_loop is not true, create aggregated-file json and return the subtotal dictionary of statsrunner.aggregate.aggregate_file().
    else:
        statsrunner.aggregate.aggregate_file(
            stats_module, stats_json, os.path.join(output_dir, "aggregated-file", folder, xmlfile.removesuffix(".xml"))
        )


def loop_folder(folder, args, data_dir, output_dir):
    """Given a folder, returns a list of XML files in folder."""
    if not os.path.isdir(os.path.join(data_dir, folder)) or folder == ".git":
        return []
    files = []
    for xmlfile in os.listdir(os.path.join(data_dir, folder)):
        try:
            files.append((os.path.join(data_dir, folder, xmlfile), output_dir, folder, xmlfile, args))
        except UnicodeDecodeError:
            traceback.print_exc(file=sys.stdout)
            continue
    return files


def loop(args):
    """Loops through all specified folders to convert data to JSON output.

    Args:
        args: Object containing program run options (set by CLI arguments at runtime. See __init__ for more details).
    """
    if args.folder:
        files = loop_folder(args.folder, args, data_dir=args.data, output_dir=args.output)
    else:
        files = []
        for folder in os.listdir(args.data):
            files += loop_folder(folder, args, data_dir=args.data, output_dir=args.output)

    if args.multi > 1:
        from multiprocessing import Pool

        pool = Pool(args.multi)
        pool.map(process_file, files)
    else:
        list(map(process_file, files))

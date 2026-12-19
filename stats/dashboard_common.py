import json
import os

CODELISTS = {"1": {}, "2": {}}
for major_version in ["1", "2"]:
    for codelist_file in os.listdir(f"helpers/codelists/{major_version}"):
        codelist_name = codelist_file.removesuffix(".json")
        CODELISTS[major_version][codelist_name] = set(
            c["code"] for c in json.load(open(f"helpers/codelists/{major_version}/{codelist_file}"))["data"]
        )


def get_currency(iati_activity_object, budget_pd_transaction):
    """Returns the currency used for a budget, planned disbursement or transaction value. This is based
    on either the currency specified in value/@currency, or the default currency specified in
    iati-activity/@default-currency).
    """

    # Get the default currency (specified in iati-activity/@default-currency)
    currency = iati_activity_object.element.attrib.get("default-currency")

    # If there is a currency within the value element, overwrite the default currency
    if budget_pd_transaction.xpath("value/@currency"):
        currency = budget_pd_transaction.xpath("value/@currency")[0]

    # Return the currency
    return currency

from collections import defaultdict
from decimal import Decimal, InvalidOperation

from helpers.currency_conversion import get_USD_value

from stats.common import transaction_date
from stats.common.decorators import (
    memoize,
    no_aggregation,
    returns_number,
    returns_numberdict,
    returns_numberdictdict,
    returns_numberdictdictdict,
)

from .dashboard_common import CODELISTS, get_currency


class PublisherStats(object):
    pass


class ActivityFileStats(object):
    pass


class ActivityStats(object):
    blank = False

    @no_aggregation
    def iati_identifier(self):
        try:
            return self.element.find("iati-identifier").text
        except AttributeError:
            return None

    @returns_numberdict
    @memoize
    def _version(self):
        allowed_versions = CODELISTS["2"]["Version"]
        parent = self.element.getparent()
        if parent is None:
            print("No parent of iati-activity, is this a test? Assuming version 1.01")
            return "1.01"
        version = parent.attrib.get("version")
        if version and version in allowed_versions:
            return version
        else:
            return "1.01"

    @returns_numberdict
    @memoize
    def _major_version(self):
        if self._version().startswith("2."):
            return "2"
        else:
            return "1"

    @returns_number
    def activities(self):
        return 1

    def _incoming_funds_code(self):
        if self._major_version() == "1":
            return "IF"
        else:
            return "1"

    def _commitment_code(self):
        if self._major_version() == "1":
            return "C"
        else:
            return "2"

    def _disbursement_code(self):
        if self._major_version() == "1":
            return "D"
        else:
            return "3"

    def _expenditure_code(self):
        if self._major_version() == "1":
            return "E"
        else:
            return "4"

    def _transaction_type_code(self, transaction):
        type_code = None
        transaction_type = transaction.find("transaction-type")
        if transaction_type is not None:
            type_code = transaction_type.attrib.get("code")
        return type_code

    def _transaction_year(self, transaction):
        t_date = transaction_date(transaction)
        return t_date.year if t_date else None

    @returns_numberdictdictdict
    def _sum_transactions_by_type_by_year(self):
        out = defaultdict(lambda: defaultdict(lambda: defaultdict(Decimal)))
        for transaction in self.element.findall("transaction"):
            value = transaction.find("value")
            if transaction.find("transaction-type") is not None and transaction.find("transaction-type").attrib.get(
                "code"
            ) in [
                self._incoming_funds_code(),
                self._commitment_code(),
                self._disbursement_code(),
                self._expenditure_code(),
            ]:

                # Set transaction_value if a value exists for this transaction. Else set to 0
                try:
                    transaction_value = 0 if (value is None or value.text is None) else Decimal(value.text)
                    out[self._transaction_type_code(transaction)][get_currency(self, transaction)][
                        self._transaction_year(transaction)
                    ] += transaction_value
                except InvalidOperation as e:
                    print("Error {}: {}".format(self.context, e))
        return out

    @returns_numberdictdictdict
    @memoize
    def sum_transactions_by_type_by_year_usd(self):
        out = defaultdict(lambda: defaultdict(lambda: defaultdict(Decimal)))

        # Loop over the values in computed in _sum_transactions_by_type_by_year() and build a
        # dictionary of USD values for the currency and year
        for transaction_type, data in list(self._sum_transactions_by_type_by_year().items()):
            for currency, years in list(data.items()):
                for year, value in list(years.items()):
                    # FIXME currently there's no currency data in this repo
                    # after 2014, it is better to use 2014 than silently failing
                    if year > 2014:
                        year = 2014
                    if None not in [currency, value, year]:
                        out[transaction_type]["USD"][year] += get_USD_value(currency, value, year)
        return out

    def _sum_transactions(self, transaction_type):
        return sum(self.sum_transactions_by_type_by_year_usd().get(transaction_type, {}).get("USD", {}).values())

    @memoize
    def _sum_commitments_and_disbursements(self):
        return (
            self._sum_transactions("C")
            + self._sum_transactions("2")
            + self._sum_transactions("D")
            + self._sum_transactions("3")
        )

    @returns_numberdict
    def sum_commitments_and_disbursements_by_activity_id_usd(self):
        sum_commitments_and_disbursements_usd = self._sum_commitments_and_disbursements()
        if sum_commitments_and_disbursements_usd:
            return {self.iati_identifier(): sum_commitments_and_disbursements_usd}
        else:
            return {}

    @returns_numberdictdict
    def child_activities_by_activity_id(self):
        out = defaultdict(dict)
        for related_activity in self.element.xpath("related-activity[@type=2]"):
            out[self.iati_identifier()][related_activity.attrib.get("ref")] = 1
        return out


class OrganisationFileStats(object):
    pass


class OrganisationStats(object):
    pass


class AllDataStats(object):
    pass

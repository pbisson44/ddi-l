Feature: Lint DDI documents against configurable rules
  As a metadata reviewer
  I want lint findings with a rule, a severity and a location
  So that I can fix documents that are schema-valid but still wrong

  Scenario: The linter names the rule and the element
    Given a new study titled "Lint demo" for agency "example.org"
    When I add a variable "Income" without a label
    Then linting reports a "warning" from rule "ddi.maintainable.labels"
    And that finding is located at an element path ending in "Variable"

  Scenario: Every registered profile can be run on a clean document
    Given a new study titled "Profiles" for agency "example.org"
    And the study has a variable "Age" labelled "Age in years"
    Then every registered lint profile runs without raising

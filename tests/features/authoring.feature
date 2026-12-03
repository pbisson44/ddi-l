Feature: Author a DDI 3.3 study
  As a metadata author
  I want to describe a survey's questions and variables in Python
  So that I can publish DDI Lifecycle XML that validates and lints clean

  Background:
    Given a new study titled "Household Survey" for agency "example.org"

  Scenario: A labelled study is valid and lints clean
    When I add a question "How old are you?" labelled "Age question"
    And I add a variable "Age" labelled "Age in years" measuring that question
    Then the study has 1 question and 1 variable
    And schema validation reports no issues
    And linting reports no findings

  Scenario: Saving and reopening keeps the content
    Given the study has a variable "Age" labelled "Age in years"
    When I save the study and open the file again
    Then the reopened study has a variable named "Age" labelled "Age in years"
    And the reopened study is attributed to agency "example.org"

  Scenario: An unlabelled variable is reported by the linter, not the schema
    When I add a variable "Income" without a label
    Then schema validation reports no issues
    And linting reports a "warning" from rule "ddi.maintainable.labels"

  Scenario: Removing an item takes it out of the study
    Given the study has a variable "Age" labelled "Age in years"
    When I remove that variable
    Then the study has 0 questions and 0 variables

  Scenario: A new item gets an identifier and the first version
    When I add a variable "Age" labelled "Age in years"
    Then the variable has a non-empty identifier at version "1"

  Scenario: Questions, variables and universes link what they refer to
    Given the study has a concept "Age"
    And the study has a universe "Adults 18+" defined by that concept
    When I add a question "How old are you?" labelled "Age question" about that concept
    And I add a variable "age" labelled "Age in years" measuring that question, describing that universe
    Then the variable refers to the question and the universe, and to no concept
    And the question and the universe refer to the concept
    And schema validation reports no issues
    And linting reports no findings

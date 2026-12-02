Feature: Hand a study to Colectica as one item per fragment
  As a metadata author who builds studies in Python
  I want to turn the whole study into a FragmentInstance in one call
  So that Colectica Designer or Repository can take each item as its own

  Scenario: Every item of a study gets a fragment of its own
    Given a new study titled "My Study" for agency "ca.statcan"
    When I add a question "How old are you?" labelled "Age of respondent"
    And I add a variable "age" labelled "Age in years" measuring that question
    And I convert the study to a fragment
    Then the fragment holds, in order, a StudyUnit, DataCollection, QuestionScheme, QuestionItem, LogicalProduct, VariableScheme and Variable
    And the question scheme refers to the question by reference
    And the fragment's top-level reference names the study
    And the fragment validates and lints clean

  Scenario: The study keeps its identity
    Given a new study titled "My Study" for agency "ca.statcan"
    And the study has a variable "age" labelled "Age in years"
    When I convert the study to a fragment
    Then the variable in the fragment has the same identifier and version as in the study

  Scenario: An export from Colectica comes back unchanged
    Given the Colectica export "pets_instrument.ddi33.xml"
    When I convert the export to a fragment
    Then the result is the export, byte for byte

  Scenario: Only DDI 3.3 converts
    Given the DDI file "minimal_instance_3_2.xml"
    When I read it
    And I try to convert it to a fragment
    Then a model error says the document "Only DDI 3.3"

  Scenario: The command converts a file
    Given a working directory
    When I run "ddi to-fragment" on "example_instance.xml" into the working directory
    Then the fragment it wrote validates against the DDI 3.3 schema

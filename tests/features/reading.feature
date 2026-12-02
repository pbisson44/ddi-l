Feature: Read and validate DDI Lifecycle 3.1, 3.2 and 3.3
  As a data curator receiving DDI from other tools
  I want every supported version read and checked against its own schema
  So that problems are reported with a location instead of failing silently

  Scenario Outline: A minimal instance of each version validates
    Given the DDI file "<file>"
    When I read it
    Then its DDI version is detected as "<version>"
    And schema validation of the file reports no errors

    Examples:
      | file                     | version |
      | minimal_instance_3_1.xml | 3.1     |
      | minimal_instance_3_2.xml | 3.2     |
      | minimal_instance.xml     | 3.3     |

  Scenario Outline: A missing identifier is reported with its line
    Given the DDI file "<file>"
    When I read it
    Then schema validation of the file reports an error containing "Missing required identification element(s): ID"
    And that error is located at "/DDIInstance"

    Examples:
      | file                                |
      | invalid_instance_3_1_missing_id.xml |
      | invalid_instance_3_2_missing_id.xml |
      | invalid_instance_missing_id.xml     |

  Scenario: Malformed XML is refused with its position
    Given XML text that is not well formed
    When I try to read it
    Then a parse error is raised at line 3
    And the error message mentions "Malformed XML"

  Scenario: Earlier versions are read-only
    Given the DDI file "minimal_instance_3_1.xml"
    When I try to open it for editing
    Then a model error says the document "declares 3.1"

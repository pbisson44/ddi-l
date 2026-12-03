Feature: Use the ddi command as a quality gate
  As a pipeline maintainer
  I want the ddi command to exit non-zero on errors
  So that invalid metadata cannot pass a CI job

  Scenario Outline: Validation exit codes
    When I run "ddi validate" on "<file>"
    Then the command exits with status <status>

    Examples:
      | file                            | status |
      | minimal_instance.xml            | 0      |
      | invalid_instance_missing_id.xml | 1      |

  Scenario: An unknown lint profile is a usage error, stated once
    When I run "ddi lint --profile bogus" on "minimal_instance.xml"
    Then the command exits with status 1
    And standard error is exactly "Error: Unknown lint profile requested: bogus"

  Scenario: JSON conversion round-trips back to XML
    Given a working directory
    When I run "ddi to-json" on "minimal_instance.xml" into the working directory
    And I run "ddi from-json" on the JSON it wrote
    Then the command exits with status 0
    And the XML it wrote validates against the DDI 3.3 schema

  Scenario: Supported versions are listed
    When I run "ddi versions"
    Then the command exits with status 0
    And standard output lists the versions "3.1", "3.2" and "3.3"

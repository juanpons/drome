@area-7.4
Feature: Training a model: academia
  A node reads a Model version's weights as an input, refused where it cannot be read; an artifact
  the size of a model's weights passes through unchanged; and a complaint about a Dataset item
  asks a person.

  @BS-514 @FS-546
  Scenario: A node reads a Model version's weights as an input
    Given "t1" is a program node reading the model "mw"
    When "t1" runs and reports the digests of its inputs
    Then they hold the weights digest of "mw" version 1

  @BS-515 @FS-546
  Scenario: A Model input is the version resolved at admission
    Given "t1" is a program node reading the model "mw", and its job is admitted
    And "owner" applies a version 2 of "mw" with other weights
    When "t1" runs and reports the digests of its inputs
    Then they hold the weights digest of "mw" version 1
    But not the weights digest of "mw" version 2

  @BS-516 @FS-547
  Scenario: A Model input with no weights is rejected
    Given the Model "remote" is declared with an endpoint and no weights
    And "t1" is a program node reading the model "remote"
    When its job is submitted
    Then the job is rejected, naming "t1" and "remote"
    And no attempt of it exists

  @BS-526 @FS-556
  Scenario: A Model input on an agent node is rejected
    Given "a1" is an agent node reading the model "mw"
    When its job is submitted
    Then the job is rejected, naming "a1"
    And no attempt of it exists

  @BS-527 @FS-557
  Scenario: A Model input whose weights are not stored is rejected
    Given "owner" applies a version 3 of "mw" whose weights digest names bytes never imported
    And "t1" is a program node reading the model "mw@3"
    When its job is submitted
    Then the job is rejected, naming "t1", "mw" and that digest
    And no attempt of it exists

  @BS-517 @FS-548
  Scenario: Reading a Model's weights is using it
    Given the weights of "mw" version 1 are private to "p-4711"
    And "t1" is a program node reading the model "mw" and nothing else, that emits "done"
    When "t1" runs
    Then the output of "t1" is private to "p-4711"

  @BS-518 @FS-549
  Scenario: An artifact of 16 GiB passes through unchanged
    Given 16 GiB of random bytes are imported into the Dataset "big"
    And "t1" is a program node reading the Dataset "big", that emits what it read
    When "t1" runs and reports the digest of what it read
    Then the reported digest, the imported digest and the digest of the output of "t1" are equal
    And the output of "t1", read through the API, has that digest

  @BS-521 @FS-559
  Scenario: A complaint about a Dataset item asks a person
    Given the Dataset "pairs" also holds the item "bad"
    And "train" is a program node reading the Dataset "pairs", whose program complains of "bad" with the reason "not a training example" and exits
    When "train" runs on the CPU
    Then the attempt of "train" ends with the failure class "upstream", its complaint naming the digest of "bad"
    And no new attempt of any node starts
    And "train" is blocked with exactly 1 open question, naming the digest of "bad", "pairs", its version and "not a training example"

# Review of MR !5617

Findings are separated by `### N.` headings with no `---` between them.

### 1. assignToCompany note

📍 **Start thread on:** `src/Controller/CompanyController.php`, line 42, new side
The `assignToCompany` call should validate the company exists before assigning.

### 2. TachoController constructor

📍 **Start thread on:** `src/Controller/TachoController.php`, line 18, new side
The constructor takes too many dependencies; consider extracting a factory.

### 3. Old-side removal

📍 **Post on:** `src/Legacy/Old.php`, line 7, old side
This dead branch can be removed.

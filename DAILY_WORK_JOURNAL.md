# Tailwyndz Propel Internship – Daily Work Journal

**Intern:** Aadhi Pranesh S S
**Repo:** [https://github.com/AadhiPranesh/propel-git-showcase](https://github.com/AadhiPranesh/propel-git-showcase)

## November 25, 2026

### Git Micro-Commits, Conventional Commits & Merge Conflicts

- *Learned:* Splitting edits into atomic micro-commits with Conventional Commits (feat:, fix:, docs:, merge:) and detailed descriptions improves code review clarity and rollback safety; isolating features on dedicated branches prevents breaking master.

- *Hands-On:* Initialized propel-git-showcase (calculator.py, validator.py, README.md), used interactive partial staging (git add -p) to split two fixes in calculator.py into separate micro-commits, and resolved a two-branch merge conflict (feat/strict-email-check vs. master) in validator.py using VS Code's 3-way Merge Editor.

- **Sources:** [https://git-scm.com/doc](https://git-scm.com/doc) | [https://www.conventionalcommits.org/en/v1.0.0/](https://www.conventionalcommits.org/en/v1.0.0/)  [https://youtu.be/GzZUVxVSymg?si=vZL5cWfLwsvaYBJq](https://youtu.be/GzZUVxVSymg?si=vZL5cWfLwsvaYBJq) | [https://youtu.be/pjkWGgkY7N4?si=k66oG-aNzjcAMocM](https://youtu.be/pjkWGgkY7N4?si=k66oG-aNzjcAMocM)

## November 26, 2026

### Git Command Lifecycle (Basic to Intermediate)

- *Learned:* When to use each command across setup (config, init for new local repos vs. clone for existing remote repos), daily staging (status, diff, diff --staged, add, add -p, commit, log --oneline --graph --all), branching (branch, checkout -b, switch, merge, branch -d), remote sync (remote -v, fetch to inspect safely vs. pull to fetch + merge, push), and recovery (commit --amend, restore, stash, revert for safe undo on pushed commits vs. reset for unpushed local commits).

- *Hands-On:* Practiced git log --oneline --graph --all, git commit --amend, and git revert in propel-git-showcase and synced with origin/master.

- **Sources:** [https://git-scm.com/docs](https://git-scm.com/docs) | [https://git-scm.com/book/en/v2/Git-Branching-Basic-Branching-and-Merging](https://git-scm.com/book/en/v2/Git-Branching-Basic-Branching-and-Merging) | [propel-git-showcase/gitcommands.md at master · AadhiPranesh/propel-git-showcase](https://github.com/AadhiPranesh/propel-git-showcase/blob/master/gitcommands.md) | [https://youtu.be/qAgkFa5VsCc?si=6xWJK0rfJzp_PCdE](https://youtu.be/qAgkFa5VsCc?si=6xWJK0rfJzp_PCdE)  | [https://youtu.be/yPbTmrqNi_A?si=luJNKQ4uxYQ8IVNh](https://youtu.be/yPbTmrqNi_A?si=luJNKQ4uxYQ8IVNh)

### SSH vs. HTTPS Authentication

- *Learned:* SSH uses asymmetric cryptography (local private key + GitHub public key) to eliminate cached credential conflicts across multiple accounts, whereas HTTPS is mainly used when corporate firewalls block SSH port 22.

- *Hands-On:* Generated an Ed25519 key pair (ssh-keygen -t ed25519), registered the public key on GitHub, verified via ssh -T [git@github.com](mailto:git@github.com), migrated propel-git-showcase from HTTPS to SSH (git remote set-url origin), and pushed commits over SSH.

- **Sources:** [https://docs.github.com/en/authentication/connecting-to-github-with-ssh](https://docs.github.com/en/authentication/connecting-to-github-with-ssh) | [https://youtu.be/snCP3c7wXw0?si=kF3VzQH-O_d5vu55](https://youtu.be/snCP3c7wXw0?si=kF3VzQH-O_d5vu55) | [https://youtu.be/BD1dCyTIT4k?si=YOdek7IUzlWyECqw](https://youtu.be/BD1dCyTIT4k?si=YOdek7IUzlWyECqw)

### IDE Coding Agent Efficiency & Markdown (.md)

- *Learned:* Routing routine edits to lightweight models, scoping prompts to exact files (#file), and opening a fresh chat session per task lowers token usage and preserves context accuracy. Markdown (.md) avoids the heavy XML styling overhead of .docx files, reducing token consumption and providing clear structural hierarchy (#, -, code blocks) for AI agents.

- *Hands-On:* Structured README.md in propel-git-showcase with clean Markdown syntax, verified rendering in VS Code Preview (Ctrl + Shift + V), and pushed the commit over SSH.

- **Sources:** [https://docs.github.com/en/copilot/using-github-copilot/copilot-chat/prompt-engineering-for-copilot-chat](https://docs.github.com/en/copilot/using-github-copilot/copilot-chat/prompt-engineering-for-copilot-chat) | [https://www.markdownguide.org/basic-syntax/](https://www.markdownguide.org/basic-syntax/) |  [https://youtu.be/GzZUVxVSymg?si=Q9dxPrxkpPrwPU-T](https://youtu.be/GzZUVxVSymg?si=Q9dxPrxkpPrwPU-T) | [https://youtu.be/pjkWGgkY7N4?si=k66oG-aNzjcAMocM](https://youtu.be/pjkWGgkY7N4?si=k66oG-aNzjcAMocM)

## November 27, 2026

### Docker Basics

- Understood the problem Docker solves (eliminating *"it works on my machine"* environment mismatches by packaging applications with their runtime and dependencies).

- Learned the core architecture and lifecycle: **Dockerfile** (step-by-step build instructions), **Docker Image** (read-only packaged snapshot), and **Docker Container** (live, isolated running instance).

- Explored the broader Docker ecosystem, including **Docker Hub** (image registry), **Volumes** (persistent data storage), **Port Mapping** (exposing container ports to the host), **Container Networking ** and **Docker Compose** for multi-container applications.

- Reviewed how containers differ from traditional Virtual Machines (sharing the host OS kernel for faster startup and lower overhead) and watched a Tamil tutorial (*Docker in Half Hour* by JVL Code) covering Docker Desktop/WSL2 setup and basic CLI commands (docker pull, docker build, docker run, docker ps, docker images).

- Source:  [https://youtu.be/1U0gyq8qN7A?si=63RDKm6IahuVd5vQ](https://youtu.be/1U0gyq8qN7A?si=63RDKm6IahuVd5vQ)

### Markdown & README (.md) Documentation

- Reviewed core Markdown syntax (headings, lists, bold/italic text, links, and fenced code blocks) and how README.md files structure project overviews, setup instructions, and architecture notes for both developers and AI agents.

## December 2, 2026

### Use Case & SMART Objective

- Reviewed the Threadline business context (\~180 physical stores + online channel) and defined the core problem: flat Week 18 (30%) and Week 23 (50%) markdowns cause margin leakage on inelastic items and end-of-season overstock on slow movers.

- Framed the project goal using the SMART framework—targeting a containerized elasticity model, markdown optimizer, and What-If agent over Weeks 2–6 that outperforms a naive demand baseline on accuracy and the static 30%/50% rule on simulated seasonal profit.

### Data Requirements, Metrics & Candidate Models

- Specified the required data grain (style, store/channel, week), minimum 2+ year historical time span (4+ seasonal cycles for out-of-time validation), and raw base variables needed for future feature engineering.

- Defined core evaluation metrics (Price Elasticity of Demand, WAPE/RMSE, Simulated Gross Margin Lift, and End-of-Season Sell-Through Rate) and outlined a preliminary shortlist of candidate models (Log-Log panel regression, constrained LightGBM, and constrained optimization).

### Real Public Data Sourcing & Gap Audit (Zero Synthetic Data)

- Audited 8 real public retail datasets (Dominick's Finer Foods, H&M Personalized Fashion, dunnhumby Complete Journey & Breakfast at the Frat, M5 Walmart, VN1, Rohlik v2, and Online Retail II) and explicitly rejected revenue-only (Walmart Recruiting) and synthetic (dunnhumby Let's Get Sort-of-Real) sources.

- Selected **Dominick's Finer Foods** as the 1 primary recommendation (native weekly store-UPC grain with real PROFIT margins, SALE deal codes, and store competitor-distance proxies) and **H&M Personalized Fashion** as a separate fashion lifecycle companion

- Documented multi-table merge plans and non-synthetic proxy strategies for missing Inventory and Competitor Price

## December 3, 2026

### Work Completed Today

- Reviewed and compared the shortlisted datasets: LemeBase Set C, Set D and VN2.

- Selected LemeBase Set C as the proposed primary dataset based on its historical duration, sales, pricing, unit cost and inventory availability.

- Explored the feasibility of using Set D and VN2 as supporting datasets.

- Designed the data architecture and ER diagram with nine entities, including four dimension tables and five fact tables.

- Defined primary keys, foreign keys, table relationships and product–store–week analytical granularity.

- Prepared a preliminary mapping between the proposed database schema and the selected primary dataset.

### Key Learnings

- Understood the fact constellation schema and relationships between dimension and fact tables.

- Learned that datasets with similar attributes cannot be directly merged without validating their business context and common keys.

- Understood the importance of inventory, promotions, seasonality and competitor pricing in price elasticity estimation.

### Challenges Identified

- Missing competitor pricing information.

- Limited availability of certain promotional and inventory attributes.

- Dataset compatibility and exact column-level schema mapping require further validation.

## December 4, 2026

**Previous Feedback:** Refine the database schema, validate the primary dataset against business requirements, and develop a strategy to address missing entities and attributes.

### Work Completed Today

- Database Schema Refinement: Redesigned the ER diagram with 15 entities to establish a structured data architecture aligned with the project objectives.

- Attribute-Level Data Mapping: Classified attributes as directly available, derivable, conditionally derivable, and unavailable.

- Data Derivation Strategy: Identified transformation methods, business logic, and conditions required to derive attributes from existing data.

- Data Quality Assessment: Analyzed sales classifications, promotional indicators, discount percentages, return transactions, and inventory records.

- Gap Analysis: Identified critical data limitations in promotional activities, competitor pricing, geographical information, and product lifecycle details.

- Modeling Feasibility Assessment: Evaluated the potential impact of missing attributes on price elasticity estimation and markdown optimization.

- The current primary dataset provides a foundation for model development. However, insufficient promotional information and uncertainty about pricing conditions may limit the reliability of elasticity estimates and markdown recommendations.

  
## December 7, 2026

### 1. Tasks Completed

- Reviewed the ER diagram and its entity relationships based on previous mentor feedback.
- Performed detailed attribute mapping using the Visuelle 2.0 dataset.
- Classified attributes into four categories: **Directly Available, Derivable, Conditionally Available, and Missing**.
- Identified source files and derivation methods for the required attributes.
- Evaluated product hierarchy, store channels, geographical information, seasonal data, sales, pricing, and inventory attributes.
- Reviewed dataset feasibility against the project's business objectives and minimum success criteria.
- Documented the limitations and challenges faced during dataset collection.

### 2. Key Findings

- The dataset contains **5,355 products across 110 stores**, with 12 lifecycle weeks of sales and pricing information per matched product–store pair.
- Sales and price information are suitable for developing a short-term forecasting and markdown simulation prototype.
- Historical stock availability, product costs, and explicit promotion information remain insufficient.
- Predictive price sensitivity can be estimated, but true causal price elasticity cannot be established reliably with the available data alone.

### 3. Challenges Faced

- Limited historical coverage compared to the business requirement.
- Missing essential attributes required for profit optimization.
- Difficulty reconstructing accurate inventory balances.
- Limited availability of publicly accessible fashion retail datasets covering all business requirements.
- Identifying reliable derivation methods without introducing unsupported assumptions.

---
## December 8, 2026

**Dataset:** [Visuelle 2.0 – Kaggle](https://www.kaggle.com/datasets/dqhdqmcttdqx/visuelle2)

**ER Diagram:** [Threadline ER Diagram V7](https://app.diagrams.net/#G1AAngfjD0IEPyslwRC3B8P7lxu32o2KOx#%7B%22pageId%22%3A%22threadline-business-er-v7%22%7D)

### 1. Work Done

- Reviewed the ER diagram and its alignment with the business requirements.
- Analyzed the current dataset's suitability for price elasticity estimation and markdown optimization.
- Compared Visuelle 2.0 with previously explored datasets to identify their strengths and limitations.
- Evaluated the impact of missing essential attributes on the accuracy and feasibility of the business solution.
- Explored alternative methodologies to address missing promotion, inventory, pricing, and cost information.
- Identified potential approaches for developing the markdown optimization prototype within the available data constraints.

### 2. Key Findings

- Sales quantity and normalized price information support initial price sensitivity estimation.
- Missing promotion information limits the ability to distinguish the impact of price changes from promotional activities.
- Missing opening inventory restricts accurate stock availability and clearance calculations.
- The absence of actual unit cost prevents reliable profit optimization.
- The available 12-week lifecycle data limits markdown recommendations for Weeks 18 and 23.
- Visuelle 2.0 remains suitable for a forecasting and markdown simulation prototype, subject to clearly documented assumptions and limitations.

---

## 09 December 2026

### 1. Work Done

- Presented the project problem statement and proposed ER diagram during the mentor review session.
- Reviewed the existing schema based on the feedback received from the mentor.
- Identified additional attributes related to product pricing, unit cost, city and store format to improve the data model.
- Evaluated the possibility of incorporating synthetic data to address missing essential attributes.
- Reviewed entity relationships and attribute requirements to improve alignment with the business objectives.
- Assessed the additional data requirements for developing a reliable price elasticity and markdown optimization engine.

---

## 10 December 2026

### 1. Work Done

- Refined the ER diagram based on the feedback received during the previous mentor review.
- Consolidated Product Group, Category and Style into a single Product dimension to simplify the data model.
- Redesigned the schema from 15 entities to 10 entities.
- Reviewed the placement of regular price, unit cost and historical pricing attributes to minimize unnecessary data duplication.
- Reviewed additional store attributes, including city, to support store-level analysis.
- Evaluated the advantages and disadvantages of consolidating the product hierarchy into a single dimension.
- Reviewed entity relationships, primary keys and foreign keys to maintain data consistency.

### 2. Key Findings

- Consolidating the product hierarchy reduces query complexity and simplifies analytical operations.
- The simplified schema provides a more efficient structure for price elasticity analysis and markdown optimization.
- Historical selling prices and discounts must be retained to analyze price changes over time.
- The consolidated product dimension continues to support product group, category and style-level analysis.

---

## 11 December 2026

### 1. Work Done

- Conducted a detailed entity-wise and attribute-level review of the revised ER diagram.
- Analyzed the purpose, source, availability and business relevance of individual attributes.
- Reviewed the mapping between the proposed schema and the primary dataset.
- Analyzed the weekly sales, normalized pricing and discount information available in the dataset.
- Investigated repeated price values across different product-store combinations.
- Reviewed the significance of lifecycle weeks and their relationship with seasonal markdown decisions.

### 2. Key Findings

- The combination of product, store and lifecycle week is essential for identifying individual weekly observations.
- Identical normalized price values across different products do not necessarily indicate duplicate records.
- Normalized pricing information requires careful interpretation before calculating actual selling prices and discount amounts.
- Product lifecycle weeks and business season weeks represent different time dimensions and should be handled appropriately.
- Attribute-level validation helps identify unnecessary attributes, data dependencies and potential inconsistencies in the schema.
- Understanding the dataset structure and attribute semantics is essential before proceeding with data preprocessing and price elasticity estimation.
# 14 December 2026

## 1. Work Done

- Initiated synthetic data generation to address missing attributes in the finalized ER schema.
- Defined realistic business rules and assumptions for generating missing data.
- Implemented synthetic data generation for a portion of the required attributes while preserving the original Visuelle 2.0 dataset.
- Established relationships between original, derived and synthetic attributes.
- Performed preliminary validation of the generated data to ensure consistency and accuracy.
- Completed approximately 50% of the synthetic data generation process.

## 2. Key Findings

- Synthetic data generation helps address essential data gaps in the existing dataset.
- Business constraints and attribute dependencies must be considered during data generation.
- Preserving original observations is essential for maintaining dataset integrity.
- Preliminary validation helps identify inconsistencies during synthetic data generation.

---

# 15 December 2026

## 1. Work Done

- Completed the remaining synthetic data generation process across the finalized 10 entities.
- Generated missing information related to promotions, inventory, pricing, unit cost, competitor pricing and seasonal attributes.
- Reviewed the product launch date and season calendar to ensure consistency with the lifecycle data.
- Extended the existing 12-week product lifecycle to a simulated 26-week lifecycle to support markdown optimization.
- Integrated original, derived and synthetic attributes while preserving the original Visuelle 2.0 observations.
- Reviewed the entity-wise distribution of original, derived and synthetic data.
- Documented the synthetic data generation methodologies, business rules, assumptions and limitations.
- Completed the synthetic dataset preparation phase.

## 2. Key Findings

- Synthetic data generation addresses the essential data gaps required for prototype development.
- The simulated 26-week lifecycle enables the evaluation of markdown strategies for Weeks 18 and 23 under defined assumptions.
- Generated pricing and unit cost information supports simulated profit and margin calculations.
- Differentiating original, derived and synthetic attributes ensures data transparency and traceability.
- Maintaining realistic business constraints and consistent entity relationships is essential for reliable simulation.
  
# 16 December 2026

## 1. Work Done

- Completed data validation and quality assessment across all 10 entities of the hybrid dataset.
- Checked missing values, duplicate records, entity relationships, pricing calculations, inventory consistency and business-rule compliance.
- Performed 110 validation checks, resulting in 100 passed checks, eight warnings, two unverified checks and zero failures.
- Completed data preprocessing, including data integration, missing-value handling, feature preparation and chronological dataset splitting.
- Prepared separate datasets for price elasticity modeling and markdown optimization.
- Discussed data validation, preprocessing and the upcoming EDA approach during the mentor review session.

## 2. Key Findings

- The hybrid dataset achieved a technical data quality score of 95.29%.
- Data integration was completed without duplicate records or data loss.
- Missing values must be handled based on their business meaning rather than applying common replacement methods.
- Chronological dataset splitting helps prevent data leakage during model development.
- Synthetic data limitations must be considered during modeling and evaluation.

---

# 17 December 2026

## 1. Work Done

- Completed the data preprocessing pipeline using the finalized hybrid dataset.
- Integrated the required entities while maintaining data consistency and weekly data granularity.
- Handled missing values based on their business significance.
- Performed feature engineering and classified attributes according to their modeling requirements.
- Applied chronological data splitting to prevent data leakage.
- Prepared separate datasets for price elasticity estimation and markdown optimization.
- Consolidated the preprocessing implementation into a single reproducible Python script.
- Prepared the final data preprocessing report and technical documentation.

## 2. Key Findings

- Proper data integration ensures consistency across multiple entities.
- Missing values require different treatment depending on their business meaning.
- Chronological data splitting supports reliable model evaluation.
- Feature selection and classification help prevent irrelevant variables and data leakage.
- The preprocessed hybrid dataset provides the foundation for exploratory data analysis and subsequent model development.

---

# 18 December 2026

## 1. Work Done

- Completed Exploratory Data Analysis (EDA) using a Jupyter Notebook.
- Analyzed sales distributions, pricing patterns, discounts and promotional activities.
- Examined inventory availability, stockout patterns and their relationship with observed sales.
- Investigated seasonal demand patterns and product lifecycle trends.
- Analyzed relationships between pricing, demand and other relevant business variables.
- Evaluated potential features for price elasticity estimation and markdown optimization.
- Documented key findings, visualizations, feature recommendations and dataset limitations.

## 2. Key Findings

- Pricing, promotions, inventory availability and seasonality are important factors in demand modeling.
- Zero sales do not necessarily indicate zero demand, as stockouts may influence observed sales.
- EDA was conducted using training data while preserving the final test period for unbiased model evaluation.
- Synthetic data requires careful interpretation when evaluating business outcomes.
- Exploratory analysis provides a foundation for feature selection and model development.
- The dataset is ready to proceed with model development, subject to the identified assumptions and limitations.

---

# 21 December 2026

## 1. Work Done

- Presented the complete data preprocessing pipeline and the generated datasets during the mentor review session.
- Explained data integration, duplicate handling, missing-value treatment, feature engineering and chronological data splitting.
- Discussed synthetic data generation, the incorporation of controlled randomness and the reliability of the resulting datasets.
- Reviewed and corrected the Feature Engineering Dictionary and Missing Value Treatment documentation.
- Verified the preprocessing documentation against the implemented code and generated datasets.
- Discussed the suitability of the training, validation and testing data distributions with the mentor.
- Prepared EDA visualizations, analytical findings and explanations for the upcoming mentor review.

## 2. Key Findings

- The preprocessing pipeline successfully passed 40 validation checks, with four warnings and no failures.
- No duplicate records were identified at the product-store-week level.
- Meaningful missing values should be preserved rather than replaced indiscriminately.
- The chronological data split consists of 67.11% training, 9.79% validation and 23.10% testing data.
- Alternative data splits can be evaluated during model development to improve predictive performance.
- The mentor reviewed and accepted the preprocessing approach, while the EDA review was scheduled for the following day.


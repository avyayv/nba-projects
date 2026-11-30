"""NBA analytics projects from 2020-21 (analyzeball.com), rewritten.

Each module is one project:

- ``elam``           win probability under the Elam ending (exact, no simulation)
- ``winprob``        in-game win probability from play-by-play
- ``shotcharts``     clustering player shot profiles across three eras
- ``lastpass``       where the pass before a shot comes from (SportVU tracking)
- ``shotmodel``      what makes a jumper go in (XGBoost + SHAP on tracking features)
- ``tracking``       helpers for SportVU tracking data (shot release, ball handler)

``nbaprojects.build`` regenerates every JSON file the website reads.
"""

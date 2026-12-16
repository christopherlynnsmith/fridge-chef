# Week 4: Fridge to Recipe (MMV)

## 1. The Contract (I/O)

**Input:** A single text box answering "What's in your fridge?" Also add an option on uploading a photo of the contents of your fridge.  

**Output:** One recipe (title, ingredients, steps) and an AI-generated photo of the dish. 

## 2. The Magical Moment

Practical personalization ("It actually used my random ingredients!").

## 3. Scope Discipline (What we are NOT building)

Just the recipe. No grocery store mapping, shopping lists, dietary filters, or meal planners.

## 4. Personality / Signature Detail

The culinary voice of the AI—is it a strict budget planner who is focused on nutrition.

## 5. Storage of recipes and categorization of recipes with tag words.


The app needs to save the generated recipes to a database ideally  - google cloud firestore. The images need to be saved to google cloud storage.
The recipes needs to be categorized as either breakfast, lunch, dinner or snacks or desserts.
Each recipe should include tag words, description, ingredients, instructions, image name and cooking time.


### Navigation: 
There should be 4 top level items on the navigation.
1. Home: The home page should display a search bar and a button to generate a recipe. It should also display a list of recently generated recipes.
2. Recipes: The recipes page should display a list of all generated recipes.
3. Categories: The categories page should display a list of all categories.
4. word cloud: The word cloud page should display a word cloud of all the tag words.


### Admin section
The app needs an admin login section to allow an admin user to delete recipes from the database, and also remove images from the cloud storage.

The password can be generated using an online password generator.  The user name can be "admin".

The admin url should be "/admin-recipe".

The admin section should allow the admin to view  all recipes, delete any recipe and search and find a recipe to delete.
The search can be done by recipe name, category or tag words. The UI inside the admin section can show  tag words also.


### Page structure:


generate a schema for these recipes.
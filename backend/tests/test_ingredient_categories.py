"""Stored ingredient categories survive renaming/reloads and owner changes win over defaults."""
import uuid
import httpx
import psycopg
from tests.test_flow import A, DSN, login
from app.ingredient_catalog import seed_ingredient_categories


def test_category_assignment_is_persistent_and_owner_only():
    owner, kitchen, front = login('owner'), login('kitchen1'), login('front1')
    name = 'category-test-' + uuid.uuid4().hex[:10]
    assert httpx.get(A + '/ingredient-categories').status_code == 401
    for headers in (kitchen,front):
        assert httpx.post(A + '/admin/ingredient-categories',headers=headers,json={'name':name}).status_code == 403
    response = httpx.post(A + '/admin/ingredient-categories',headers=owner,json={'name':name,'sort_order':1000})
    assert response.status_code == 201, response.text
    category_id, ingredient_id = response.json()['id'], None
    try:
        created = httpx.post(A + '/admin/ingredients',headers=owner,json={'name':name,'category_id':category_id})
        assert created.status_code == 201, created.text
        ingredient_id = created.json()['id']
        assert httpx.put(A + f'/admin/ingredients/{ingredient_id}',headers=owner,json={'name':name+'-renamed'}).status_code == 200
        listed = next(row for row in httpx.get(A + '/ingredients',headers=kitchen).json() if row['id']==ingredient_id)
        assert listed['category_id'] == category_id and listed['category_name'] == name
        assert httpx.patch(A + f'/ingredients/{ingredient_id}/status',headers=kitchen,json={'status':'out'}).status_code == 200
        with psycopg.connect(DSN) as conn:
            with conn.cursor() as cur:
                seed_ingredient_categories(cur)
        listed = next(row for row in httpx.get(A + '/ingredients',headers=kitchen).json() if row['id']==ingredient_id)
        assert listed['category_id']==category_id and listed['status']=='out'
        other = next(row for row in httpx.get(A + '/ingredient-categories',headers=owner).json() if row['name']=='อื่นๆ')
        assert httpx.put(A + f'/admin/ingredients/{ingredient_id}',headers=owner,json={'category_id':other['id']}).status_code == 200
        listed = next(row for row in httpx.get(A + '/ingredients',headers=kitchen).json() if row['id']==ingredient_id)
        assert listed['category_name']=='อื่นๆ' and listed['status']=='out'
    finally:
        with psycopg.connect(DSN) as conn:
            if ingredient_id is not None:
                conn.execute('DELETE FROM ingredients WHERE id=%s AND name=%s',(ingredient_id,name+'-renamed'))
            conn.execute('DELETE FROM ingredient_categories WHERE id=%s AND name=%s',(category_id,name))


def test_invalid_category_rejected_without_creating_ingredient():
    owner = login('owner')
    name = 'invalid-category-' + uuid.uuid4().hex[:10]
    response = httpx.post(A + '/admin/ingredients',headers=owner,json={'name':name,'category_id':2147483647})
    assert response.status_code == 400 and response.json()['code']=='BAD_INGREDIENT_CATEGORY'
    assert not any(row['name']==name for row in httpx.get(A + '/admin/ingredients',headers=owner).json())

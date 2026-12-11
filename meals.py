from datetime import date, time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from common import ensure_editable
from db import get_db
from meal_rules import check_meal, fill_calories, sum_nutrients
from meal_store import delete_meal, insert_meal, meal_date, meals_for_day, replace_meal
from weeks import is_editable, today_local

router = APIRouter(tags=["meals"])


class MealItemIn(BaseModel):
    food_name: str = Field(max_length=100)
    portion_desc: Optional[str] = Field(default=None, max_length=50)
    calories: Optional[int] = Field(default=None, ge=0, le=10000)
    protein_g: Optional[float] = Field(default=None, ge=0, le=1000)
    fat_g: Optional[float] = Field(default=None, ge=0, le=1000)
    carbs_g: Optional[float] = Field(default=None, ge=0, le=1000)
    sugar_g: Optional[float] = Field(default=None, ge=0, le=1000)
    fiber_g: Optional[float] = Field(default=None, ge=0, le=1000)
    sodium_mg: Optional[int] = Field(default=None, ge=0, le=50000)


class MealIn(BaseModel):
    eaten_on: date
    eaten_at: time
    items: list[MealItemIn]


def clean_items(m: MealIn):
    items = []
    for i in m.items:
        item = i.model_dump()
        item["food_name"] = item["food_name"].strip()
        item["portion_desc"] = (item["portion_desc"] or "").strip() or None
        items.append(fill_calories(item))
    error = check_meal(items)
    if error:
        raise HTTPException(status_code=400, detail=error)
    return items


def own_meal_date(cursor, user, meal_id):
    eaten_on = meal_date(cursor, user["id"], meal_id)
    if eaten_on is None:
        raise HTTPException(status_code=404, detail="找不到這一餐")
    return eaten_on


@router.get("/meals")
def list_meals(day: Optional[date] = None, user: dict = Depends(current_user), conn=Depends(get_db)):
    today = today_local(user["timezone"])
    if day is None or day > today:
        day = today
    meals = meals_for_day(conn.cursor(), user["id"], day)
    return {
        "date": str(day),
        "editable": is_editable(day, today),
        "meals": meals,
        "totals": sum_nutrients([m["totals"] for m in meals]),
    }


@router.post("/meals")
def add_meal(m: MealIn, user: dict = Depends(current_user), conn=Depends(get_db)):
    ensure_editable(m.eaten_on, user)
    items = clean_items(m)
    meal_id = insert_meal(conn.cursor(), user["id"], m.eaten_on, m.eaten_at, items)
    conn.commit()
    return {"id": meal_id}


@router.put("/meals/{meal_id}")
def update_meal(meal_id: int, m: MealIn, user: dict = Depends(current_user), conn=Depends(get_db)):
    cursor = conn.cursor()
    ensure_editable(own_meal_date(cursor, user, meal_id), user)
    ensure_editable(m.eaten_on, user)
    items = clean_items(m)
    replace_meal(cursor, user["id"], meal_id, m.eaten_on, m.eaten_at, items)
    conn.commit()
    return {"status": "updated"}


@router.delete("/meals/{meal_id}")
def remove_meal(meal_id: int, user: dict = Depends(current_user), conn=Depends(get_db)):
    cursor = conn.cursor()
    ensure_editable(own_meal_date(cursor, user, meal_id), user)
    delete_meal(cursor, user["id"], meal_id)
    conn.commit()
    return {"status": "deleted"}

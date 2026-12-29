from django.urls import path

from . import views

app_name = "catalog"
urlpatterns = [
    path("", views.track_list, name="track_list"),
    path("about/", views.about, name="about"),
    path("tracks/<int:pk>/", views.track_detail, name="track_detail"),
    path("tracks/<int:pk>/favorite/", views.set_favorite, name="set_favorite"),
    path("tracks/<int:pk>/opened/", views.track_opened, name="track_opened"),
    path("pieces/not-found/", views.piece_not_found, name="piece_not_found"),
    path("sets/", views.set_list, name="set_list"),
    path("sets/<slug:slug>/", views.set_detail, name="set_detail"),
    path("sets/<slug:slug>/quantity/", views.set_quantity, name="set_quantity"),
    path("collection/", views.collection, name="collection"),
    path("collection/pieces/", views.collection_pieces, name="collection_pieces"),
]

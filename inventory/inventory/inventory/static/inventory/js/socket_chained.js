'use strict';
document.addEventListener('DOMContentLoaded', function () {

    var dataField = document.getElementById('socket_chained_data');
    var building  = document.getElementById('id_building_selector');
    var floor     = document.getElementById('id_floor_selector');
    var space     = document.getElementById('id_space');
    var area      = document.getElementById('id_common_area');

    if (!dataField || !building || !floor || !space || !area) return;

    var DATA = JSON.parse(dataField.value);

    function fill(select, options) {
        select.innerHTML = '<option value="">---------</option>';
        options.forEach(function (o) {
            var opt = document.createElement('option');
            opt.value = o.id;
            opt.textContent = o.name;
            select.appendChild(opt);
        });
    }

    function reset(select) {
        select.innerHTML = '<option value="">---------</option>';
        select.disabled = true;
    }

    reset(floor); reset(space); reset(area);

    building.addEventListener('change', function () {
        reset(floor); reset(space); reset(area);
        var bd = DATA[this.value];
        if (!bd) return;
        fill(floor, Object.entries(bd.floors).map(function (e) {
            return { id: e[0], name: e[1].label };
        }));
        floor.disabled = false;
    });

    floor.addEventListener('change', function () {
        reset(space); reset(area);
        var fd = DATA[building.value] && DATA[building.value].floors[this.value];
        if (!fd) return;
        fill(space, fd.spaces);
        fill(area,  fd.common_areas);
        space.disabled = false;
        area.disabled  = false;
    });

});

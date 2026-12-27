"""平面网格创建与摆放。四边形 + UV, 三种朝向, 可选相机适配。"""

import math
import bpy
import bmesh
import mathutils


# 基础四边形(局部 XZ 竖立, 面朝 -Y, 与官方 Import Images as Planes 一致)
_VERTS = (
    mathutils.Vector((-0.5, 0.0, 0.0)),
    mathutils.Vector((0.5, 0.0, 0.0)),
    mathutils.Vector((0.5, 0.0, 1.0)),
    mathutils.Vector((-0.5, 0.0, 1.0)),
)
_UVS = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))


def create_plane(name, width, height, orientation='STANDING',
                 location=(0, 0, 0), camera=None, origin='CENTER'):
    """创建带 UV 的平面网格对象(未链接到场景)。

    竖立模式的网格基准坐标 z ∈ [0, h](底边在 z=0):
    origin='BOTTOM' 保持底边中点为原点(立牌), origin='CENTER' 下移 h/2 让中心为原点。
    """
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()

    sx = width
    sy = height
    verts = []
    if orientation == 'FLOOR':
        # XY 平面, 面朝 +Z
        raw = [mathutils.Vector((v.x * sx, v.z * sy, 0.0)) for v in _VERTS]
    else:
        # XZ 竖立, 面朝 -Y
        raw = [mathutils.Vector((v.x * sx, 0.0, v.z * sy)) for v in _VERTS]
        if origin == 'CENTER':
            # 底边已在 z=0; CENTER 时整体下移半高, 让中心落在 location 上
            for v in raw:
                v.z -= sy * 0.5

    for co in raw:
        verts.append(bm.verts.new(co))
    bm.faces.new(verts)
    bm.verts.ensure_lookup_table()

    uv_layer = bm.loops.layers.uv.new()
    for face in bm.faces:
        for loop, uv in zip(face.loops, _UVS):
            loop[uv_layer].uv = uv

    bm.to_mesh(mesh)
    mesh.update()
    bm.free()

    obj = bpy.data.objects.new(name, mesh)

    if orientation == 'CAMERA' and camera is not None:
        # 平面局部 -Y(法线) 对齐相机视线方向(法线指向相机)
        cam_quat = camera.matrix_world.to_quaternion()
        pre = mathutils.Euler((math.radians(-90.0), 0.0, 0.0)).to_quaternion()
        obj.rotation_mode = 'QUATERNION'
        obj.rotation_quaternion = cam_quat @ pre

    obj.location = location
    return obj


def camera_placement(camera, width, height, distance, fit=False, margin=1.0):
    """计算'适配相机'摆放的位置与尺寸。fit=True 时铺满视野。"""
    from .utils import camera_frame_size
    mw = camera.matrix_world
    view_dir = (mw.to_quaternion() @ mathutils.Vector((0.0, 0.0, -1.0))).normalized()
    if fit:
        fw, fh = camera_frame_size(camera, distance)
        scale_w = fw / width if width > 0 else 1.0
        scale_h = fh / height if height > 0 else 1.0
        s = min(scale_w, scale_h) * margin
        width *= s
        height *= s
    location = mw.translation + view_dir * distance
    return width, height, location


def apply_billboard(obj, camera):
    """始终朝向相机。平面法线为局部 -Y, 图像上方为局部 +Z, 故 up_axis 必须用 UP_Z。

    旧实现写 UP_Y 与 TRACK_NEGATIVE_Y 轴向冲突, 约束退化为不旋转(相机偏离正前方时平面不跟随)。
    """
    con = obj.constraints.new('TRACK_TO')
    con.target = camera
    con.track_axis = 'TRACK_NEGATIVE_Y'
    con.up_axis = 'UP_Z'
    return con

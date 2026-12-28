// Local, offline preview builder. Compiled with the separately installed McFile and Bfres readers.
// Extended requests also return a transformed normal and neutral vertex shading.
using System;
using System.IO;
using System.Text;
using System.Runtime.InteropServices;

public static class Zstd {
    [DllImport("libzstd", CallingConvention=CallingConvention.Cdecl)]
    static extern UIntPtr ZSTD_findFrameCompressedSize(byte[] p, UIntPtr n);
    [DllImport("libzstd", CallingConvention=CallingConvention.Cdecl)]
    static extern UIntPtr ZSTD_decompress(byte[] dst, UIntPtr cap, byte[] p, UIntPtr n);
    public static byte[] DecompressMagiclessFrame(byte[] raw, int start, int size, out int len) {
        if(size < 256 || size > 67108864) throw new InvalidDataException();
        byte[] data=new byte[raw.Length-start+4], result=new byte[size];
        BitConverter.GetBytes(0xfd2fb528u).CopyTo(data,0);
        Buffer.BlockCopy(raw,start,data,4,raw.Length-start);
        int n=checked((int)ZSTD_findFrameCompressedSize(data,(UIntPtr)data.Length).ToUInt64());
        len=n-4;
        int used=checked((int)ZSTD_decompress(result,(UIntPtr)size,data,(UIntPtr)n).ToUInt64());
        Array.Resize(ref result,used);
        return result;
    }
}

class PreviewMesh {
    static byte[] Read(byte[] raw, int quality) {
        bool attributes=(quality&128)!=0;
        quality&=127;
        int ib,vb,ni,nv;
        var file=McFile.DecompressMC(raw,out ib,out vb,out ni,out nv);
        var bf=new Bfres(file,ib);
        var block=new MemoryStream();
        var dst=new BinaryWriter(block);
        var xyzw=new float[4];
        foreach(var model in bf.Models) foreach(var shape in model.Shapes) {
            if(shape.Meshes.Count==0 || (!attributes && shape.SkinCount>1)) continue;
            var mesh=shape.Meshes[Math.Min(quality,shape.Meshes.Count-1)];
            var v=model.Vtx[shape.Vtx];
            var pos=v.Find("_p0");
            var normal=v.Find("_n0");
            var paint=v.Find("_c0");
            if(pos==null || mesh.Prim!=3 || mesh.Count<=0 || mesh.Count%3!=0 || mesh.Count>1500000) continue;
            double[] bone=shape.Bone<model.Bones.Count ? model.Bones[shape.Bone].World : null;
            var indices=v.Find("_i0");
            var name=Encoding.UTF8.GetBytes(shape.Material<model.Materials.Count ? model.Materials[shape.Material] : "default");
            dst.Write(name.Length); dst.Write(name); dst.Write(mesh.Count);
            for(int j=0;j<mesh.Count;j++){
                int i=bf.Index(mesh,j)+mesh.First;
                if(i<0 || i>=v.Count) throw new InvalidDataException();
                // Blended vertices already use the model's bind space. For a
                // stationary preview use the rest pose, without a second bone transform.
                var m=shape.SkinCount>1 ? null : bone;
                if(shape.SkinCount==1 && indices!=null && bf.Read(v,indices,i,xyzw)>0){
                    int k=(int)xyzw[0];
                    if(k>=0 && k<model.MatrixToBone.Length && model.MatrixToBone[k]<model.Bones.Count)
                        m=model.Bones[model.MatrixToBone[k]].World;
                }
                if(bf.Read(v,pos,i,xyzw)<3) throw new InvalidDataException();
                for(int a=0;a<3;a++) {
                    int q=a*4;
                    float z=m==null?xyzw[a]:(float)(m[q]*xyzw[0]+m[q+1]*xyzw[1]+m[q+2]*xyzw[2]+m[q+3]);
                    if(!(z>=-10000f && z<=10000f)) throw new InvalidDataException();
                    dst.Write(z);
                }
                if(attributes) {
                    bool valid=normal!=null && bf.Read(v,normal,i,xyzw)>=3;
                    for(int a=0;a<3;a++) {
                        int q=a*4;
                        double n=!valid?0:(m==null?xyzw[a]:m[q]*xyzw[0]+m[q+1]*xyzw[1]+m[q+2]*xyzw[2]);
                        dst.Write((sbyte)Math.Round(127*Math.Min(1,Math.Max(-1,n))));
                    }
                    float ao=1;
                    if(paint!=null && bf.Read(v,paint,i,xyzw)>=3 &&
                       Math.Abs(xyzw[0]-xyzw[1])+Math.Abs(xyzw[0]-xyzw[2])<0.09 &&
                       xyzw[0]>=0 && xyzw[0]<=1) ao=xyzw[0];
                    dst.Write((byte)Math.Round(ao*255));
                }
            }
            if(block.Length>67108864)throw new InvalidDataException();
        }
        return block.ToArray();
    }
    static void Main(){
        // Cancellation closes the worker's pipes, including during a write.
        try { Serve(); } catch (IOException) { }
    }
    static void Serve(){
        var input=new BinaryReader(Console.OpenStandardInput());
        var output=new BinaryWriter(Console.OpenStandardOutput());
        for(;;) {
            int size=input.ReadInt32();
            if(size<32 || size>16777216)return;
            int lod=input.ReadByte();
            var src=input.ReadBytes(size);
            if(src.Length!=size)return;
            try {
                byte[] buffer=Read(src,lod);
                output.Write(buffer.Length); output.Write(buffer);
            } catch(Exception e) { Console.Error.WriteLine(e.Message); output.Write(0); }
            output.Flush();
        }
    }
}

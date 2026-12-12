#include "llama.h"
#include "chat.h"
#include <nlohmann/json.hpp>
#include <algorithm>
#include <cassert>
#include <iostream>
#include <memory>
#include <vector>
using json=nlohmann::json;
static std::vector<llama_token> tokenize(const llama_vocab *v,const std::string &s,bool special){
 std::vector<llama_token> ids(s.size()+16);int n=llama_tokenize(v,s.data(),s.size(),ids.data(),ids.size(),special,true);
 if(n<0){ids.resize(-n);n=llama_tokenize(v,s.data(),s.size(),ids.data(),ids.size(),special,true);}
 if(n<=0)throw std::runtime_error("TOKENIZE");ids.resize(n);return ids;
}
int main(int argc,char**argv){
 if(argc!=2)return 2;
 llama_backend_init();
 auto p=llama_model_default_params();p.vocab_only=true;p.n_gpu_layers=0;
 std::unique_ptr<llama_model,decltype(&llama_model_free)> model(llama_model_load_from_file(argv[1],p),llama_model_free);
 if(!model)throw std::runtime_error("VOCAB_LOAD");
 const auto*v=llama_model_get_vocab(model.get());auto tmpl=common_chat_templates_init(model.get(),"");
 const auto bos=llama_vocab_bos(v);const bool autobos=llama_vocab_get_add_bos(v);
 if(bos!=0||autobos)throw std::runtime_error("FROZEN_BOS");
 json input;std::cin>>input;json rows=json::array();
 for(const auto&r:input){
  common_chat_templates_inputs in;in.use_jinja=true;in.add_generation_prompt=true;in.enable_thinking=false;in.chat_template_kwargs["enable_thinking"]="false";
  for(const auto&m:r.at("messages")){common_chat_msg msg;msg.role=m.at("role").get<std::string>();msg.content=m.at("content").get<std::string>();in.messages.push_back(msg);}
  const auto rendered=common_chat_templates_apply(tmpl.get(),in).prompt.str();auto bare=tokenize(v,rendered,false),automatic=tokenize(v,rendered,true);
  if(bare!=automatic||automatic.front()!=bos||std::count(automatic.begin(),automatic.end(),bos)!=1||automatic.size()+256>4096)throw std::runtime_error("TOKEN_CONTRACT");
  rows.push_back({{"id",r.at("id")},{"rendered",rendered},{"bare",bare},{"auto",automatic},{"count",automatic.size()}});
 }
 std::cout<<json({{"status","ACTUAL_OFFLINE_VOCAB_TEMPLATE_PASS"},{"vocabOnly",true},{"gpuLayers",0},{"contexts",0},{"generationCalls",0},{"bos",bos},{"autoBos",autobos},{"rows",rows}}).dump()<<std::endl;
 tmpl.reset();model.reset();llama_backend_free();
}
